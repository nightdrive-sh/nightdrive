#!/usr/bin/env python3
"""The shared keys in Contacts' window (kit/appkeys_case.py, #5667), on five made-up people in two accounts."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
import appkeys_case  # noqa: E402

NAMES = ("Ada", "Bea", "Cai", "Dee", "Eve")
CARD = "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:%s\r\nFN:%s\r\nN:%s;%s;;;\r\nTEL;TYPE=CELL:+15550100\r\nTEL;TYPE=WORK:+15550199\r\nEND:VCARD\r\n"


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Contacts(appkeys_case.Case):
    APP, FOLDER = "contacts", "plugins/contacts/app"
    PLACES = {"list": ["j"], "sidebar": ["Tab", "j"], "card": ["j", "Return"], "narrow list": ["j"], "narrow card": ["j", "l"]}

    STUBS = {"xdg-open": "#!/bin/sh\n", "wl-copy": "#!/bin/sh\n"}

    # A narrow window's card has no rows: the contact picked is the one it shows
    def pick(self, s):
        shown = next((i for i, n in enumerate(NAMES) if n + " Example" in s["texts"]), -1)
        return super().pick(s) if s["rows"] else shown

    # The offscreen pointer rests at 8, 8, where the narrow card's back button comes: Qt 6.12 tells an item that appears
    # under it (6.11 only once the pointer moves), and its tip shows half a second later, no key's doing
    def same(self, a, b):
        def told(s):
            return {**s, "texts": [t for t in s["texts"] if t not in ("All of them", "esc")]}
        return bool(a and b) and told(a) == told(b)

    def count(self, s):
        return len(NAMES)

    def right(self, token, a, b):
        # From the card, back is to the list
        if "ContactCard" in a["focus"] and token in ("h", "←"):
            return bool(b["rows"]) and "ContactCard" not in b["focus"] and self.pick(b) == self.pick(a)
        return super().right(token, a, b)

    @classmethod
    def fill(cls, home, env):
        conf = home / ".config/contacts/accounts.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text("[account one]\ntype = carddav\naddress = one@example.com\n"
                        "[account two]\ntype = carddav\naddress = two@example.com\n")
        for i, name in enumerate(NAMES):
            folder = home / ".local/share/contacts" / ("one" if i % 2 else "two") / "card"
            folder.mkdir(parents=True, exist_ok=True)
            uid = "made-up-%d" % i
            (folder / (uid + ".vcf")).write_text(CARD % (uid, name + " Example", "Example", name))

    def test_from_the_sidebar(self):
        """With the keys in the sidebar, no key acts on what shows beside them (#5667)."""
        app, was = self.go("sidebar")
        for key in ("d", "Delete", "ctrl+BackSpace", "e"):
            now = app.press(key, quiet=300)
            self.assertEqual((now["rows"], now["texts"], now["panels"], now["field"], self.side(now)),
                             (was["rows"], was["texts"], was["panels"], was["field"], True), key)


if __name__ == "__main__":
    appkeys_case.main()
