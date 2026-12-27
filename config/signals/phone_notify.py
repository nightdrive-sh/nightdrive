"""A notification asked for on the phone (#6165): a rule's notify action with "phone": true, Claude's
notifications_send and follow-ups, `nightdrive notifications send --phone`. Its sender shows it on this computer as any
other; here it also passes the bus as

  phone.notify  {title, body, by: rule | claude | command, rule?: its id, or followup-ID}

which Companion takes to the phone (config/companion/lib/askedpush.py), also with you at the computer. Not a reminder:
nothing stays open and it has no Done.

missing() says why the phone would get none, asked as one is set up, so it never goes nowhere in silence. A rule marked
for the Hub needs none of this: its notifications go to the phone from there (rules_hub.py).
"""
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
TOPIC = "phone.notify"
UNIT = "nightdrive-companion.service"
TITLE_MAX, BODY_MAX = 200, 600      # characters: more than a push carries (phones.TITLE, BODY), which cuts it
TURN_ON = "Nightdrive's iOS app on the phone: tap the computer's name at the top, then turn Notifications on"


def data(title, body="", by="command", rule=""):
    return {"title": str(title)[:TITLE_MAX], "body": str(body or "")[:BODY_MAX], "by": by, **({"rule": rule} if rule else {})}


def send(title, body="", by="command", rule="", src="signals"):
    """→ whether the bus had it (signal_send.send); whether the phone gets it is missing()'s to say."""
    import signal_send
    return signal_send.send(src, TOPIC, data(title, body, by, rule))


def server_on():
    """Whether Companion is on here (`companion on`): `companion off` keeps the subscriptions, but nothing may go"""
    try:
        return subprocess.run(["systemctl", "--user", "is-active", "--quiet", UNIT], stdin=subprocess.DEVNULL,
                              timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def missing(on=None):
    """Why no phone gets this computer's notifications, with what turns them on; "" when one does."""
    lib = os.path.realpath(os.path.join(HERE, "../companion/lib"))
    if lib not in sys.path:
        sys.path.append(lib)        # last: none of its names hide ours
    import phones
    if not (on or server_on)():
        return "Companion is off on this computer, so no phone gets its notifications: nightdrive companion on, then in " + TURN_ON
    if importlib.util.find_spec("cryptography") is None:
        return "Notifications on the phone need python3-cryptography: sudo dnf install python3-cryptography"
    if not phones.companion_push():
        return "No phone gets this computer's notifications yet. In " + TURN_ON
    return ""


def acts(rule):
    return [a for k in ("do", "on_expire") for a in (rule.get(k) if isinstance(rule.get(k), list) else [])
            if isinstance(a, dict)]


def wanted(rule):
    """Whether one of the rule's notifications is to go to the phone from this computer."""
    return not rule.get("hub") and any(a.get("type") == "notify" and a.get("phone") is True for a in acts(rule))
