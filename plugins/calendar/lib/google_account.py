#!/usr/bin/env python3
"""The Google accounts' state and their removal, for `calendar google` and the window's Settings (#4081).

    google_account.py status [--check] [--json]   each [google NAME]: its address, and whether it is signed in
    google_account.py remove NAME                 the account gone: its section, its keyring entries, its events here

status reads only the keyring: signed in is a token there. --check also asks Google, by refreshing the token once (the
access token got is thrown away; vdirsyncer gets its own), whether it still holds: Google signs out a token whose
password changed, that the user took back, or of an External client in testing after 7 days, and then says
invalid_grant. That account's state is "expired": `calendar google NAME` signs in again.

remove takes the account out of calendars.conf as lines (the user's comments elsewhere stay, google_move.py's way), its
token and client secret out of the keyring (the token taken back at Google too, so it can't be used again), and its
calendars' folders, colours and state here. The events stay on Google.
"""

import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import colors
import google
import google_move
import remind
import sources
import sync_signals

REVOKE_URL = "https://oauth2.googleapis.com/revoke"
# What a state means in a line (the CLI's list; the window words its own)
WORDS = {"signed_in": "signed in", "signed_out": "not signed in", "expired": "signed out by Google: sign in again",
         "unknown": "signed in (Google didn't answer)"}


def accounts():
    """[{name, address, client_id, off}] of calendars.conf's [google NAME] sections, in order (off ones too: they are
    still the user's to remove)"""
    found = []
    for section, values in sources.own().items():
        kind, _, name = section.partition(" ")
        if kind == "google":
            found.append({"name": name, "address": values.get("address", ""), "client_id": values.get("client-id", ""),
                          "off": values.get("off", "").lower() in sources.YES})
    return found


def calendar_count(name):
    """How many of the account's calendars the sync has brought (its folders; an ICS calendar's default isn't one)"""
    base = sources.DATA_DIR / name
    return sum(1 for p in base.iterdir() if p.is_dir() and p.name != sources.FEED) if base.is_dir() else 0


def refresh(client_id, secret, token):
    """Google's answer to a refresh of the token: "signed_in", "expired" (invalid_grant) or "unknown" (no answer, or
    another error, which a sign-in again wouldn't mend for sure: shown as signed in, with the problem)"""
    body = urllib.parse.urlencode({"client_id": client_id, "client_secret": secret, "grant_type": "refresh_token",
                                   "refresh_token": token["refresh_token"]}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(google.TOKEN_URL, data=body), timeout=google.HTTP_TIMEOUT):
            return "signed_in", ""
    except urllib.error.HTTPError as e:
        try:
            error = json.loads(e.read()).get("error", "")
        except ValueError:
            error = ""
        if error == "invalid_grant":
            return "expired", ""
        return "unknown", error or f"HTTP {e.code}"
    except OSError as e:
        return "unknown", str(getattr(e, "reason", e))


def client_secret(account):
    """The account's client secret from its client-secret-cmd, or "" (google.account() exits instead)"""
    cmd = sources.own().get(f"google {account['name']}", {}).get("client-secret-cmd", "")
    got = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True) if cmd else None
    return got.stdout.strip() if got and got.returncode == 0 else ""


def status(check=False):
    rows = []
    for a in accounts():
        token = google.keyring_get(a["name"])
        state, problem = ("signed_in" if token else "signed_out"), ""
        if token and check:
            secret = client_secret(a)
            state, problem = refresh(a["client_id"], secret, token) if secret else ("unknown", "no client secret")
        rows.append({"name": a["name"], "address": a["address"], "off": a["off"], "state": state, "problem": problem,
                     "calendars": calendar_count(a["name"])})
    return rows


def revoke(token):
    """The token taken back at Google, best effort: removed here, it is gone for us either way"""
    body = urllib.parse.urlencode({"token": token["refresh_token"]}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(REVOKE_URL, data=body), timeout=google.HTTP_TIMEOUT).close()
    except OSError:
        pass


def remove(name):
    header = f"google {name}"
    if header not in sources.own():
        sys.exit(f"calendar: no [{header}] in {sources.CALENDARS}")
    token = google.keyring_get(name)
    if token:
        revoke(token)
    google.logout(name)
    subprocess.run(["secret-tool", "clear", "service", google.KEYRING_SERVICE, "google-client", name],
                   capture_output=True)
    text = google_move.drop_section(sources.CALENDARS.read_text(), header)
    tmp = sources.CALENDARS.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(sources.CALENDARS)
    # Its calendars' folders, but an ICS calendar of the same name keeps its own (default: sources.py)
    base = sources.DATA_DIR / name
    if base.is_dir():
        for p in base.iterdir():
            if p.is_dir() and p.name != sources.FEED:
                shutil.rmtree(p, ignore_errors=True)
        try:
            base.rmdir()
        except OSError:
            pass
    shutil.rmtree(sources.STATUS_DIR / name, ignore_errors=True)
    prefix = f"{name}/"
    picked = colors.chosen()
    if any(k.startswith(prefix) and not k.startswith(prefix + sources.FEED) for k in picked):
        colors.save({k: v for k, v in picked.items() if not k.startswith(prefix) or k.startswith(prefix + sources.FEED)})
    # Its events leave the reminders' and the sync's state, so the next sync doesn't announce each as removed; an ICS
    # calendar of the same name (NAME/default|… and NAME/default/…) keeps its own
    own_feed = (f"{prefix}{sources.FEED}|", f"{prefix}{sources.FEED}/")
    for path in (remind.SEEN, remind.SNOOZED, sync_signals.SNAPSHOT):
        google_move.rename_keys(path, prefix, "", drop=True, keep=own_feed)
    try:
        sources.write()      # vdirsyncer's config without its pair
    except SystemExit:
        pass                 # a broken calendars.conf elsewhere: the next sync reports it
    print(f"Removed {name}: its calendars are gone from this computer, and stay on Google.")


def main(argv):
    if argv[:1] == ["remove"] and len(argv) == 2:
        remove(argv[1])
    elif argv[:1] == ["status"]:
        rows = status(check="--check" in argv)
        if "--json" in argv:
            print(json.dumps(rows))
        elif not rows:
            print("No Google accounts: calendar google NAME ADDRESS adds one.")
        for r in [] if "--json" in argv else rows:
            print(f"{r['name']}  {r['address']}  {WORDS[r['state']]}" + (f" ({r['problem']})" if r["problem"] else "")
                  + (", off" if r["off"] else ""))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
