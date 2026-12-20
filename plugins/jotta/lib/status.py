#!/usr/bin/env python3
"""Jottacloud's state for Claude's jotta_status (mcp.json): jotta-cli status --json, cut to what answers "is Jotta up to
date": logged in, the Sync folder's files here and in Jottacloud, what moves now, and jotta-cli's own status line.

The account's e-mail, name and photo are left out: no question about syncing needs them. The status line ("Up to date
- 2026-12-20 22:40:11") is only in jotta-cli's text output, which is read for that line and its Mode alone."""
import json
import re
import subprocess
import sys
import time

CLI = "jotta-cli"
TIMEOUT = 20          # jottad answers at once; a hung daemon mustn't hold Claude's call (mcp.json's timeout: two calls)
LIST_MAX = 10         # files named in uploading/downloading; the counts say the rest


class Trouble(Exception):
    pass


def run(*args):
    try:
        r = subprocess.run([CLI, "status", *args], capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        raise Trouble("jotta-cli isn't installed: install the Jottacloud plugin (Launcher › Plugins).")
    except subprocess.TimeoutExpired:
        raise Trouble(f"jottad didn't answer in {TIMEOUT} s: run_jottad starts it again.")
    if r.returncode != 0:
        said = (r.stderr or r.stdout).strip().splitlines()
        text = said[-1] if said else "jotta-cli status failed"
        if "login" in text.lower() or "unauthorized" in text.lower():
            raise Trouble(f"Not logged in to Jottacloud ({text}): jotta-cli login in a terminal.")
        raise Trouble(f"jotta-cli status failed: {text} (is jottad running? run_jottad starts it)")
    return r.stdout


def text_lines(text):
    """The Sync section's Status and Mode lines of jotta-cli's text output, e.g. {"status": "Up to date - …"}. Only
    that section's: a backup folder's own Status line comes later, and with Sync off it would read as Sync's."""
    out, inside, seen = {}, False, False
    for line in text.splitlines():
        if re.match(r"\s*Sync\s*:\s*$", line):
            inside = True
            continue
        if not inside:
            continue
        if re.match(r"\s*-{5,}\s*$", line):
            if seen:
                break                          # the rule after its lines ends the section
            continue
        seen = True
        m = re.match(r"\s*(Status|Mode)\s*:\s*(.+?)\s*$", line)
        if m and m.group(1).lower() not in out:
            out[m.group(1).lower()] = m.group(2)
    return out


def files(moving):
    """Uploading/Downloading as jotta-cli gives them (a map keyed by the file, or a list): their count and a few names"""
    names = list(moving) if isinstance(moving, (dict, list)) else []
    return len(names), [str(n) for n in names[:LIST_MAX]]


def iso(ms):
    if not ms:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(ms / 1000))


def summary(raw, text=""):
    sync = raw.get("Sync") or {}
    st = raw.get("State") or {}
    local, remote = sync.get("Count") or {}, sync.get("RemoteCount") or {}
    up, up_names = files(st.get("Uploading"))
    down, down_names = files(st.get("Downloading"))
    words = text_lines(text)
    out = {
        "logged_in": bool(raw.get("User")),
        "sync": bool(sync.get("Enabled")),
        "folder": sync.get("RootPath") or None,
        "files": local.get("Files"), "bytes": local.get("Bytes"),
        "remote_files": remote.get("Files"), "remote_bytes": remote.get("Bytes"),
        "folders": sync.get("FolderCount"),
        "uploading": up, "downloading": down,
        "last_update": iso(sync.get("LastUpdateMS")),
        "status": words.get("status"), "mode": words.get("mode"),
        "usage_bytes": ((raw.get("User") or {}).get("AccountInfo") or {}).get("Usage"),
    }
    if up_names:
        out["uploading_files"] = up_names
    if down_names:
        out["downloading_files"] = down_names
    # jotta-cli's own words when it gave them; else nothing moving and the same count of files on both sides. The
    # byte counts differ a little even when it says Up to date, so they aren't compared.
    if out["status"]:
        out["up_to_date"] = out["status"].lower().startswith("up to date")
    else:
        out["up_to_date"] = bool(out["sync"] and not up and not down and out["files"] == out["remote_files"])
    out["line"] = line(out)
    return out


def line(s):
    if not s["logged_in"]:
        return "Jottacloud isn't logged in."
    if not s["sync"]:
        return "Jottacloud's Sync is off."
    if s["uploading"] or s["downloading"]:
        return f"Jottacloud is syncing: {s['uploading']} uploading, {s['downloading']} downloading."
    if s["up_to_date"]:
        return f"Jottacloud is up to date ({s['files']} files in {s['folder']})."
    return f"Jottacloud: {s['status'] or 'not up to date'}."


def main():
    try:
        raw = json.loads(run("--json"))
        try:
            text = run()
        except Trouble:
            text = ""                      # the JSON is enough; the line is a bonus
    except Trouble as e:
        print(e, file=sys.stderr)
        return 1
    except ValueError:
        print("jotta-cli status --json gave no JSON: is this jotta-cli too old?", file=sys.stderr)
        return 1
    print(json.dumps(summary(raw, text), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
