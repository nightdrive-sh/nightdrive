"""battery.charger_weak on the signal bus (#5854): plugged in, but the battery drains. devices.py feeds it.

What is weak is topbar/scripts/charger.py's to say, with its state shared with the top bar. UPower tells when to look
(the battery's power, charge or state changed, a plug went in); only while the battery drains with the charger in, or
the warning is on, is it read every POLL_S, as charger.py wants to see it hold.
"""
import os, sys

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../topbar/scripts"))
import charger  # noqa: E402

POLL_S = 10


class Charger:
    """send(topic, data) sends; later(seconds, fn) calls fn once after them; read() is charger.py's reading;
    turned() is called when `weak` has changed, but not at the start (dev_power.py's battery.low goes by it)."""

    def __init__(self, send, later, read=charger.read, turned=lambda: None):
        self.send, self.later, self.read, self.turned = send, later, read, turned
        self.weak = False
        self.told = False       # sent for this charger: again only after it has been unplugged
        self.waiting = False    # a reading is on its way

    def changed(self, first=False):
        """Something moved. At the start a warning already on (the sensor restarted) is only noted."""
        r = self.read()
        was, self.weak = self.weak, r["weak"]
        if not r["online"]:
            self.told = False
        elif r["weak"] and not self.told:
            self.told = True
            if not first:
                self.send("battery.charger_weak", {"percent": charger.percent(), "offered_w": whole(r["offered_w"]),
                                                   "drain_w": whole(r["drain_w"]), "text": r["text"]})
        if (r["draining"] or r["weak"]) and not self.waiting:
            self.waiting = True
            self.later(POLL_S, self.again)
        if self.weak != was and not first:
            self.turned()

    def again(self):
        self.waiting = False
        self.changed()
        return False            # GLib: this timer is done


def whole(w):
    return None if w is None else int(w + 0.5)
