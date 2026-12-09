"""Alarms (Dashboard #3747 › Säännöt › alarm, #3754): what a notification isn't enough for. "When Matti replies,
alarm me": a big card on the main display (Quickshell's AlarmCard) and a sound every REPEAT_S seconds until it is
acknowledged, through Do not disturb. The broker keeps them; a rule's alarm action, `nightdrive alarm TEXT` and
Claude raise one, and the card, `nightdrive alarm ack` and Claude acknowledge it.

  {"type": "alarm", "text": "Matti replied: {subject}", "title": "Matti"}   title: the rule's label unless given

Each passes the bus: alarm.raised {id, title, text, rule, label, at, signal}, alarm.acked {id, by}. signal is the one that
fired the rule, {} for none: its fields are in the text, so Claude sees that only when it may see the signal (claude_view.py). The card watches them
(SignalSocket, "shows": ["alarm"]) and asks for the ones up ({"op": "alarms"}) when it connects, so an alarm raised
before the top bar started, or under the lock, is there once it can be seen. The sound needs no card on screen: the
card plays it under the lock too. With no card connected at all (no Quickshell), an alarm comes as a critical
notification as well, so it is never lost.

They are kept in $XDG_RUNTIME_DIR/nightdrive/alarms.json too, so a restart of the bus doesn't drop one that is up;
logging out does (the runtime dir goes).
"""
import json, os, time

import wire

MAX_ALARMS = 50          # up at once; the oldest goes past it (a runaway rule must not fill the screen)
TITLE_MAX = 120
TEXT_MAX = 2000
REPEAT_S = 20            # the card's sound, again and again until acknowledged (AlarmCard.qml)


def cause(signal):
    """The signal as an alarm keeps it. Another alarm's is that one's own, so a rule on alarm.raised doesn't nest them.
    One nested so deep that alarm.raised would be refused with it inside loses its data: the alarm must come."""
    data = signal.get("data")
    if signal.get("t") == "alarm.raised" and isinstance(data, dict) and "signal" in data:
        return data["signal"]
    try:
        wire.clean({"data": {"signal": signal}})
    except ValueError:
        return {k: v for k, v in signal.items() if k != "data"}
    return signal


class Alarms:
    def __init__(self, directory, deliver, has_card, notify, log):
        self.path = os.path.join(directory, "alarms.json")
        self.deliver = deliver        # the broker's: a signal to the history, the watchers and the rules
        self.has_card = has_card      # () → True when an alarm card is connected
        self.notify = notify          # notify(title, text): the critical notification with no card
        self.log = log
        self.up = self.load()         # [alarm], oldest first
        self.acked = []               # the last ones acknowledged, for unack (an undo), in memory only

    def load(self):
        try:
            with open(self.path) as f:
                up = json.load(f)
            return [a for a in up if isinstance(a, dict) and isinstance(a.get("id"), str)][-MAX_ALARMS:]
        except (OSError, ValueError, TypeError):
            return []

    def save(self):
        try:
            tmp = self.path + ".tmp"
            old = os.umask(0o177)
            try:
                with open(tmp, "w") as f:
                    json.dump(self.up, f, ensure_ascii=False)
            finally:
                os.umask(old)
            os.replace(tmp, self.path)
        except OSError as e:
            self.log(f"signals: alarms not kept: {e}")

    def raise_(self, title, text, rule=None, label=None, now=None, signal=None):
        """A new alarm → it, or None when there is nothing to say. ValueError when one of them isn't text."""
        if any(x is not None and not isinstance(x, str) for x in (title, text, label)):
            raise ValueError("an alarm's title, text and label are text")
        title, text, label = wire.clean(title), wire.clean(text), wire.clean(label)
        text = (text or "").strip()[:TEXT_MAX]
        title = (title or label or "Alarm").strip()[:TITLE_MAX]
        if not text and not title:
            return None
        a = {"id": "a" + wire.new_id(), "title": title, "text": text, "rule": rule or "", "label": label or "",
             "at": round(time.time() if now is None else now, 3)}
        if signal is not None:
            a["signal"] = signal
        self.up.append(a)
        if len(self.up) > MAX_ALARMS:
            gone = self.up.pop(0)
            self.log(f"signals: more than {MAX_ALARMS} alarms up: {gone['id']} dropped")
        self.save()
        self.deliver({"t": "alarm.raised", "kind": "event", "src": "signals", "data": dict(a)})
        if not self.has_card():
            self.notify(title, text, a.get("signal", None if a["rule"] else {}))   # as claude_view.alarms reads it
        return a

    def ack(self, aid, by="card"):
        """Acknowledges one (or "all") → the ones acknowledged."""
        gone = [a for a in self.up if aid in (a["id"], "all")]
        if not gone:
            return []
        self.up = [a for a in self.up if a not in gone]
        self.acked = (self.acked + gone)[-MAX_ALARMS:]
        self.save()
        for a in gone:
            self.deliver({"t": "alarm.acked", "kind": "event", "src": "signals", "data": {"id": a["id"], "by": by}})
        return gone

    def unack(self, ids):
        """Acknowledged ones up again, as they were (the undo of an ack, Claude's alarm_ack) → those back."""
        back = [a for a in self.acked if a["id"] in ids]
        if not back:
            return []
        self.acked = [a for a in self.acked if a not in back]
        self.up = (self.up + back)[-MAX_ALARMS:]
        self.save()
        for a in back:
            self.deliver({"t": "alarm.raised", "kind": "event", "src": "signals", "data": dict(a, again=True)})
        return back

    def from_action(self, action, rule, signal):
        """A rule's alarm action, its fields already filled (actions.filled) from signal (rules_wait.kept_signal)."""
        return self.raise_(action.get("title"), action.get("text"), rule.get("id"), rule.get("label") or rule["on"],
                           signal=cause(signal))
