"""Whether a source that shows its own notification should show it now (Dashboard #3747 › Ilmoitukset, #3778).

Most of Nightdrive's notifications are default rules the broker shows (rules_defaults.py). A few can't be: their
notification lives on after it is shown, and the source keeps working on it. Bluetooth's Connected gains the battery a
moment later and its Disconnect button acts on the device; "No internet" is taken back when the connection goes; the
battery warning goes when the charger comes, and its Low Power button answers the source. Such an entry's template
says `"shown_by": "<the source>"`: it is still a default rule the user can mute (`rules mute default:TOPIC`) or replace
with one of their own that says "instead", but the broker doesn't show it; the source asks shows() first and shows its
own notification as before.

shows(topic, data) is False when the default rule is muted, when its own `when` doesn't hold for data, or when a rule
of the user's on that topic says instead and its `if` holds for data. Its `while` and time (for, clock) aren't looked
at here (no bus is asked): such a rule counts as firing, so a notification it replaces never shows twice. Files only,
no bus: it answers the same with the bus down.

  signals shows TOPIC [--json DATA]   exit 0: show it, 1: don't (cli.py)
"""
import rules_defaults
import rules_match
import rules_store


def shows(topic, data=None, entries=None, muted=None, rules=None):
    msg = {"t": topic, "kind": "event", "data": data or {}}
    if entries is None:
        import catalog
        entries, _ = catalog.load()
    default = rules_defaults.rules(entries, rules_defaults.read_muted() if muted is None else muted).get(topic)
    if default is None:
        return False          # muted, or no template at all: nothing of Nightdrive's to show
    if not rules_match.matches({"if": default.get("if", [])}, msg, lambda *_: None):
        return False
    mine = rules_store.read() if rules is None else rules
    replacing = [r for r in mine if r.get("instead")]
    for r in rules_match.Index(replacing).candidates(topic):
        if rules_match.matches({"if": r.get("if", [])}, msg, lambda *_: None):
            return False
    return True
