"""The syncs, as their own status commands tell them: Nightdrive Hub (`nightdrive hub status`) and this computer's backup
(`nightdrive backup status`). Both keep the last try, so nothing is sent or fetched here."""
import datetime
import json

from found import Finding, Skip, nightdrive, run, some  # noqa: I001  found first: it puts hypr/scripts on sys.path
import unit_failed as watch

LATE = 6 * 3600     # seconds without a try: the sync runs every few minutes, but not while the computer sleeps


def status(what):
    out = run([nightdrive(), what, "status", "--json"])
    try:
        answer = json.loads(out[1]) if out else None
    except ValueError:
        answer = None
    return answer if isinstance(answer, dict) else None


def age(iso):
    """Seconds since an ISO time, or None."""
    try:
        return (datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(iso)).total_seconds()
    except (TypeError, ValueError):
        return None


def unread(what):
    return [Finding("warning", f"nightdrive {what} status gives no answer", "", "See what it says:",
                    f"nightdrive {what} status")], ""


def hub():
    s = status("hub")
    if s is None:
        return unread("hub")
    if not s.get("joined"):
        raise Skip("this computer isn't joined to a Hub")
    found, url = [], s.get("url") or "the Hub"
    again = {"advice": "Try it now:", "command": "nightdrive hub sync"}
    since = f"The last sync that went through: {s.get('last_ok') or 'none yet'}."
    if s.get("state") == "offline":
        if watch.online():
            found.append(Finding("error", "The Hub can't be reached", f"{url}: {s.get('error') or 'no answer'}. {since}",
                                 "Your changes wait here meanwhile. Check that its computer is on and that Tailscale is "
                                 "connected on both, then:", "nightdrive hub sync"))
        else:
            found.append(Finding("note", "This computer is offline", "The Hub's sync waits for the network.",
                                 "Nothing to do: it goes on by itself."))
    elif s.get("state") not in ("ok", None):
        found.append(Finding("error", "The Hub's sync fails", f"{s.get('error') or s['state']}. {since}", **again))
    tried = age(s.get("last_try"))
    if tried is not None and tried > LATE:
        found.append(Finding("warning", "The Hub's sync hasn't run for a while", since, "Turn it on again:",
                             "nightdrive hub timer on"))
    elif s.get("live") is False:
        found.append(Finding("note", "The Hub syncs only every few minutes", "The sync on every change isn't running.",
                             "Turn it on:", "nightdrive hub timer on"))
    apps = {name: c for name, c in (s.get("collections") or {}).items() if isinstance(c, dict)}
    broken = [f"{name}: {c['error']}" for name, c in apps.items() if c.get("error")]
    if broken and s.get("state") != "offline":
        found.append(Finding("error", "Some apps don't sync", some(broken), **again))
    skipped = [f"{name}: {path} ({why})" for name, c in apps.items() for path, why in (c.get("skipped") or {}).items()]
    if skipped:
        found.append(Finding("warning", f"The sync leaves out {len(skipped)} file{'s' * (len(skipped) != 1)}",
                             some(skipped), "Put right what is said of each; the next sync takes it. All of them:",
                             "nightdrive hub status"))
    offsite = s.get("offsite") or {}
    if offsite.get("failed") or offsite.get("late"):
        found.append(Finding("warning", "The Hub's own backup is late",
                             f"The last one that went through: {offsite.get('last_ok') or 'none yet'}.",
                             "Look at it on the Hub's computer; the Hub's state here:", "nightdrive hub status"))
    return found, "in sync"


def backup():
    s = status("backup")
    if s is None:
        return unread("backup")
    if not s.get("configured"):
        raise Skip("not set up (Settings › Backup)")
    p = s.get("problem")
    if not p:
        return [], "up to date"
    return [Finding("error" if p.get("alert") else "note", p.get("text") or "The backup has a problem", "",
                    p.get("advice") or "Its state:", "nightdrive backup status")], ""
