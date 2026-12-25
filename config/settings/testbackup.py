"""The backup, the Hub, the settings' sync and Companion in Settings' test home (testhome.py): each status a made-up file, which
an act changes and writes down. No backup, sync or Companion of the machine's own is ever asked."""
import json
import re
import time

HOUR = 3600


def ago(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - seconds))


# In the made-up `nightdrive`. A file `refuse` holds what an act says as it fails, `silent` stops a status from answering
NIGHTDRIVE = """
  "backup status"|"hub status"|"sync status") while [[ $1 == backup && -e $HOME/hold ]]; do sleep 0.1; done; [[ -e $HOME/silent ]] || cat "$HOME/$1.json" ;;
  "backup snapshots") [[ -e $HOME/refuse ]] && { cat "$HOME/refuse" >&2; exit 1; }; cat "$HOME/kept.json" ;;
  "backup unreadable") cat "$HOME/unread.json" ;;
  "backup excludes") echo "$HOME/excludes.txt" ;;
  "backup timer") [[ -e $HOME/refuse ]] && { cat "$HOME/refuse" >&2; exit 1; }; edit backup ".timer = \\"$([[ $3 == on ]] && echo on || echo "off by you")\\"" ;;
  "backup run") [[ -e $HOME/refuse ]] && { cat "$HOME/refuse" >&2; exit 1; }
                edit backup '.running = {what: "backup", percent: 42, bytes_done: 4200000000, total_bytes: 10000000000}' ;;
  "hub sync"|"sync --json") [[ -e $HOME/refuse ]] && { cat "$HOME/refuse"; exit 1; }
                edit "$1" ".state = \\"ok\\" | .error = null | .here = [] | .last_ok = \\"$(date +%Y-%m-%dT%H:%M:%S%z)\\""; cat "$HOME/$1.json" ;;
"""
EDIT = 'edit() { jq "$2" "$HOME/$1.json" > "$HOME/$1.new" && mv "$HOME/$1.new" "$HOME/$1.json"; }\n'
COMPANION = """#!/bin/bash
%s
case $1 in
  status) cat "$HOME/companion.json" ;;
  on|off) echo "$1" >> "$HOME/companion.asked"
          [[ -e $HOME/refuse ]] && { echo "companion: $(cat "$HOME/refuse")" >&2; exit 1; }; edit companion ".state = \\"$1\\" | .running = $([[ $1 == on ]] && echo true || echo false)" ;;
esac
""" % EDIT


def backup(**more):
    return {"configured": True, "repository": "sftp:backup-box:/laptop", "state": "ok", "error": None, "last_try": ago(26 * HOUR), "last_ok": ago(26 * HOUR),
            "last_check": ago(24 * 30 * HOUR), "summary": {"total_files_processed": 360219, "data_added": 2191222337, "unreadable": 2},
            "timer": "on", "next_run": ago(-2 * HOUR), "running": None, "repository_size": 71126653918, "snapshots": 2, "problem": None, **more}


NO_BACKUP = {"configured": False, "repository": None, "last_ok": None, "last_try": None, "summary": None, "timer": None, "running": None, "problem": None}


def hub(**more):
    return {"joined": True, "url": "https://hub.example.ts.net:8470", "state": "ok", "error": None, "last_try": ago(300), "last_ok": ago(300), "live": True,
            "offsite": {"last_ok": ago(5 * HOUR), "failed": False, "late": False}, "reminders": {"on": False, "where": None},
            "lines": {"tasks": "2 sent, 1 fetched", "mail-notes": "nothing new", "remind": "nothing new"}, **more}


def sync(**more):
    return {"joined": True, "machine": "laptop", "state": "ok", "error": None, "last_ok": ago(7200), "last_try": ago(7200), "conflicts": [], "here": [], "warnings": [],
            "programs": {"missing": [], "removed_here": []}, **more}


def snapshot(i, hours, own=True):
    return {"id": i * 8, "short_id": i * 8, "time": re.sub(r"([+-]\d\d)(\d\d)$", r".128639261\1:\2", ago(hours * HOUR)), "own": own, "paths": ["/home/me"],
            "summary": {"total_files_processed": 1200, "total_bytes_processed": 5000000000, "data_added": 120000000}}


def put(home, name, data):
    new = home / (name + ".new2")
    new.write_text(json.dumps(data))
    new.replace(home / (name + ".json"))


def fill(home):
    put(home, "backup", backup())
    put(home, "hub", hub())
    put(home, "sync", sync())
    put(home, "kept", [snapshot("a", 50), snapshot("b", 24), snapshot("c", 30, False)])
    put(home, "unread", {"count": 3, "files": [{"path": "/home/me/data/mysql", "error": "permission denied"}, {"path": "/home/me/gone.txt", "error": "no such file"}]})
    put(home, "companion", {"state": "off", "running": False, "url": "https://laptop.example.ts.net:8443", "tailscale": True})
    companion = home / ".local/bin/companion"
    companion.unlink(missing_ok=True)       # may be a link to the checkout's own
    companion.write_text(COMPANION)
    companion.chmod(0o755)
