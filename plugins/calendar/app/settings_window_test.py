#!/usr/bin/env python3
"""Calendar's settings in its window (SettingsPanel, GoogleAccounts; #6272): what each row changes, by its keys, how an account stands and
what mends it, and that its words stay clear of its buttons in a narrow window. The calendar command is a stand-in that writes down what
it was asked and has two made-up accounts, one of them signed out."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402
from waituntil import until  # noqa: E402

SHELL = "plugins/calendar/app/shell.qml"
COMMAND = """#!%s
import json, os, sys, time
a = sys.argv[1:]
home = os.path.expanduser("~/")
def read(name, other):
    try:
        return json.load(open(home + name))
    except OSError:
        return other
settings = read("settings.json", {"reminders": True, "default_reminder": None, "join_notice": True})
accounts = read("accounts.json", [{"name": "work", "address": "aino@example.com", "state": "signed_in", "calendars": 2},
                                  {"name": "home", "address": "aino.with.a.long.name@example.net", "state": "signed_out", "calendars": 0}])
for row in accounts:
    row.setdefault("off", False), row.setdefault("problem", "")
said = [x for x in a if not x.startswith("--")]
if a[0] == "calendars":
    print('{"calendars": []}')
elif a[0] == "events":
    print(json.dumps({"from": a[-2], "to": a[-1], "events": []}))
elif a[0] == "reminders":
    if len(said) > 1:
        time.sleep(0.3)             # the next key comes while this is written
        open(home + "asked", "a").write(" ".join(said) + "\\n")
        key = {"join": "join_notice", "default": "default_reminder"}.get(said[1], "reminders")
        settings[key] = None if said[-1] == "none" else int(said[-1]) if said[-1].isdigit() else said[-1] == "on"
        json.dump(settings, open(home + "settings.json", "w"))
    print(json.dumps({"settings": settings}))
elif a[0] == "google" and len(said) == 1:
    if "--check" in a:
        if os.path.exists(home + "slow"):
            open(home + "checking", "w").close()
            while os.path.exists(home + "slow"):
                time.sleep(0.05)
        open(home + "checked", "a").write(".")
    print(json.dumps(accounts))
elif a[0] == "google":
    open(home + "asked", "a").write(" ".join(a) + "\\n")
    if "--remove" in a:
        json.dump([row for row in accounts if row["name"] != said[1]], open(home + "accounts.json", "w"))
    else:
        while not os.path.exists(home + "browser"):
            time.sleep(0.05)
        print("https://example.invalid/sign-in", flush=True)
        time.sleep(600)
""" % sys.executable
PROBE = r"""
        IpcHandler {
            target: "probe"
            function rows(): string {
                const p = settingsPanel, all = []
                const look = it => {
                    if (!it.visible) return
                    if (it.settingsStop === undefined) { for (const x of Array.from(it.children)) look(x); return }
                    const words = [], buttons = []
                    const inside = x => {
                        if (!x.visible) return
                        const at = x.mapToItem(it, 0, 0), box = [at.x, at.y, at.x + (x.contentWidth || x.width), at.y + x.height]
                        if (x.pill === true) { buttons.push({ label: x.label, enabled: x.enabled, box: box }); return }
                        if (x.text !== undefined && (x.text === it.title || x.text === it.note)) words.push(box)
                        for (const y of Array.from(x.children)) inside(y)
                    }
                    inside(it)
                    all.push({ title: it.title, note: it.note, tone: it.tone, words: words, buttons: buttons, width: it.width })
                }
                look(p.box)
                return JSON.stringify({ shown: p.visible, at: p.stop ? p.stop.title : "", rows: all, settings: p.settings, focus: p.activeFocus })
            }
        }
"""


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(unittest.TestCase):
    def setUp(self):
        text, mark = (ROOT / SHELL).read_text(), "        AppTestKeys {}"
        self.assertIn(mark, text)
        command = 'Quickshell.shellDir + "/../bin/calendar"'
        self.assertIn(command, text)
        text = text.replace(command, 'Quickshell.env("HOME") + "/.local/bin/calendar"', 1)
        # stays: a sign-in lasts until it is cancelled
        self.app = appkeys.App("plugins/calendar/app", stubs={"calendar": COMMAND}, stays=("calendar google home", "calendar google --check"),
                               stand_ins={SHELL: text.replace(mark, PROBE + mark, 1)})
        self.addCleanup(self.app.close)
        self.app.press("ctrl+,")
        self.wait(lambda s: len(s["rows"]) == 6, "the accounts' rows")

    def look(self):
        return json.loads(self.app.call("probe", "rows") or "{}")

    def wait(self, test, what):
        def check():
            s = self.look()
            return s if s and test(s) else None
        return until(check, what, said=self.app.output)

    def row(self, title, s=None):
        return next(r for r in (s or self.look())["rows"] if r["title"].startswith(title))

    def asked(self):
        path = self.app.home / "asked"
        return path.read_text().splitlines() if path.exists() else []

    def test_reminders(self):
        self.assertEqual(self.look()["at"], "Event reminders")
        self.app.press("Return")
        self.wait(lambda s: s["settings"]["reminders"] is False, "reminders off")
        self.app.press("j", "Right")
        self.wait(lambda s: s["settings"]["default_reminder"] == 0, "at the start")
        self.app.press("Left")
        self.wait(lambda s: s["settings"]["default_reminder"] is None, "none")
        self.app.press("j", "Space")
        self.wait(lambda s: s["settings"]["join_notice"] is False, "no Join")
        until(lambda: self.asked() == ["reminders off", "reminders default 0", "reminders default none", "reminders join off"], "the four commands")
        self.app.press("Escape")
        self.assertFalse(self.look()["shown"])
        self.assertNotRegex(self.app.output(), r"(TypeError|ReferenceError|Binding loop|Unable to assign|is not defined)")

    def test_quick_changes(self):
        self.app.press("Return", "j", "Right", "j", "Space")
        until(lambda: self.asked() == ["reminders off", "reminders default 0", "reminders join off"], "each written")
        self.wait(lambda s: s["settings"] == {"reminders": False, "default_reminder": 0, "join_notice": False}, "all three kept")

    def test_a_slow_check(self):
        """One that began before an account went doesn't bring it back."""
        home = self.app.home
        self.app.press("Escape")
        (home / "slow").touch()
        self.app.press("ctrl+,")
        until((home / "checking").exists, "the check", said=self.app.output)
        done = len((home / "checked").read_text()) if (home / "checked").exists() else 0
        self.app.press("End", "k", "BackSpace", "Return")
        self.wait(lambda s: len(s["rows"]) == 5, "the account gone")
        (home / "slow").unlink()
        until(lambda: len((home / "checked").read_text()) >= done + 2, "Google asked anew")
        self.app.state(200)
        self.assertEqual(len(self.look()["rows"]), 5)

    def test_which_account(self):
        both = [{"name": n, "address": a, "state": "signed_in", "calendars": 1} for n, a in (("one", "a@example.com"), ("two", "a@example.com"), ("bare", ""))]
        (self.app.home / "accounts.json").write_text(json.dumps(both))
        self.app.press("Escape", "ctrl+,")
        self.wait(lambda s: [r["title"] for r in s["rows"]][3:6] == ["a@example.com (one)", "a@example.com (two)", "bare"], "their names")

    def test_accounts(self):
        s = self.look()
        work, home = self.row("aino@", s), self.row("aino.with", s)
        self.assertEqual((work["note"], work["tone"], [b["label"] for b in work["buttons"]]), ("Signed in. 2 calendars.", "", ["Sign in again", "Remove"]))
        self.assertEqual((home["tone"], [b["label"] for b in home["buttons"]]), ("bad", ["Sign in", "Remove"]))
        # ⌫ on another row than an account's removes nothing
        self.app.press("BackSpace", "End", "k", "Return")
        self.wait(lambda s: "browser…" in self.row("aino.with", s)["note"], "the sign-in began")
        # Before there is a page to open, a second ⏎ neither cancels nor starts anew, and ⌫ doesn't ask
        self.app.press("Return", "BackSpace")
        s = self.look()
        self.assertEqual([(b["label"], b["enabled"]) for b in self.row("aino.with", s)["buttons"]], [("Open again", False), ("Cancel", True)])
        self.assertFalse(self.row("aino@", s)["buttons"][0]["enabled"])
        self.assertEqual((self.asked(), s["focus"]), (["google home"], True))
        (self.app.home / "browser").touch()
        self.wait(lambda s: self.row("aino.with", s)["buttons"][0]["enabled"], "the page to open")
        # The other account goes, and the keys stay on a row
        self.app.press("k", "BackSpace")
        self.assertFalse(self.look()["focus"])
        self.app.press("Return")
        s = self.wait(lambda s: len(s["rows"]) == 5 and s["at"].startswith("aino.with"), "the account gone, the keys on the next")
        self.assertIn("google work --remove", self.asked())
        self.assertTrue(s["focus"])

    def test_narrow(self):
        for width in (420, 560, 1000):
            self.app.resize(width)
            for row in self.look()["rows"]:
                with self.subTest(width=width, row=row["title"]):
                    self.assertEqual(len(row["words"]), 2)
                    for b in row["buttons"]:
                        self.assertLessEqual(b["box"][2], row["width"] + 1)
                        for w in row["words"]:
                            apart = w[2] <= b["box"][0] or b["box"][2] <= w[0] or w[3] <= b["box"][1] or b["box"][3] <= w[1]
                            self.assertTrue(apart, (w, b))


if __name__ == "__main__":
    unittest.main()
