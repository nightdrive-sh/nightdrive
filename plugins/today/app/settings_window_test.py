#!/usr/bin/env python3
"""Today's settings in its window (SettingsPanel, #6276): each row is saved as it is changed, by its keys, one command at a time, and the
review is read again once the panel closes. nightdrive is a stand-in; today.json and `today set` are the real ones, in a throwaway home."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402
from waituntil import until  # noqa: E402

SHELL = "plugins/today/app/shell.qml"
PROBE = r"""
        IpcHandler {
            target: "probe"
            function look(): string {
                const s = settings
                return JSON.stringify({ shown: s.visible, at: s.stop ? s.stop.title : "", ready: s.ready, invite: s.invite, suggest: s.suggest, few: s.few,
                                        failed: s.failed, changed: s.changed, read: store.data ? store.data.settings : null, list: list.activeFocus })
            }
            function hurry(): void {
                const s = settings
                s.change("invite", false, [Quickshell.env("HOME") + "/.local/bin/nightdrive", "rules", "mute", "default:today.morning"])
                s.change("suggest", true, [store.today, "set", "suggest", "on"])
                for (const n of [4, 5, 7]) s.change("few", n, [store.today, "set", "few", String(n)])
                Qt.quit()
            }
        }
"""
NIGHTDRIVE = appkeys_test.Today.STUBS["nightdrive"].replace("#!/bin/sh\n", """#!/bin/sh
if [ "$1" = rules ]; then
    echo "$*" >> ~/rules
    while [ -e ~/held ]; do sleep 0.05; done
    [ -e ~/broken ] && exit 1
    mkdir -p ~/.local/state/nightdrive
    if [ "$2" = mute ]; then muted='"default:today.morning"'; else muted=; fi
    echo "{\\"muted\\": [$muted]}" > ~/.local/state/nightdrive/rules-defaults.json
    exit 0
fi
""", 1)


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Settings(unittest.TestCase):
    def setUp(self):
        text, mark = (ROOT / SHELL).read_text(), "        AppTestKeys {}"
        self.assertIn(mark, text)
        self.app = appkeys.App("plugins/today/app", appkeys_test.Today.fill, stubs={**appkeys_test.Today.STUBS, "nightdrive": NIGHTDRIVE}, stays=("nightdrive rules",),
                               stand_ins={SHELL: text.replace(mark, PROBE + mark, 1)})
        self.addCleanup(self.app.close)
        self.app.press("ctrl+,")
        self.wait(lambda s: s["shown"] and s["ready"] and s["at"], "the settings")

    def wait(self, test, what):
        def check():
            s = json.loads(self.app.call("probe", "look") or "{}")
            return s if s and test(s) else None
        return until(check, what, said=self.app.output)

    def kept(self):
        return json.loads((self.app.home / ".config/nightdrive/today.json").read_text())

    def rules(self):
        path = self.app.home / "rules"
        return path.read_text().splitlines() if path.exists() else []

    def test_saved_as_changed(self):
        s = self.wait(lambda s: True, "its state")
        self.assertEqual((s["at"], s["invite"], s["suggest"], s["few"]), ("Morning notification", True, False, 0))
        self.app.press("Return")
        until(lambda: self.rules() == ["rules mute default:today.morning"], "the notification off")
        # ← → on the quiet day, faster than each is written; nothing is asked to be saved
        self.app.press("j", "j", "Right", "Right", "Right", "Left")
        until(lambda: self.kept() == {"suggest": False, "few": 2}, "the quiet day kept")
        self.assertEqual(self.wait(lambda s: True, "its state")["read"]["few"], 0)      # the review waits for the panel to close
        self.app.press("Escape")
        s = self.wait(lambda s: not s["shown"] and not s["changed"], "read again")
        self.assertEqual((s["read"]["few"], s["read"]["invite"], s["list"]), (2, False, True))
        self.app.press("ctrl+,")
        s = self.wait(lambda s: s["shown"], "open again")
        self.assertEqual((s["invite"], s["few"]), (False, 2))
        self.assertNotRegex(self.app.output(), r"(TypeError|ReferenceError|Binding loop|Unable to assign|is not defined)")

    def test_not_saved(self):
        (self.app.home / "broken").touch()
        self.app.press("Return")
        self.wait(lambda s: s["failed"].get("invite") and s["invite"], "said, and as it was")

    def test_not_saved_after_closing(self):
        (self.app.home / "broken").touch()
        (self.app.home / "held").touch()            # it fails only once the panel has closed
        self.app.press("Return", "Escape")
        self.wait(lambda s: not s["shown"], "closed")
        (self.app.home / "held").unlink()
        until(lambda: any("Couldn’t save" in t for t in self.app.state()["texts"]), "said in the window", said=self.app.output)

    def test_quit_at_once(self):
        """What is still to be written as the window closes is written."""
        self.app.call("probe", "hurry")
        until(lambda: self.kept() == {"suggest": True, "few": 7} and "rules mute default:today.morning" in self.rules(), "all kept")


if __name__ == "__main__":
    unittest.main()
