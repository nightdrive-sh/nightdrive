#!/usr/bin/env python3
"""An event being written in Calendar's editor outlives its window (#5048):
`.github/ci/check.py --test plugins/calendar/app/draft_test.py`."""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


CALENDAR = r'''#!/bin/bash
case "$1" in
    calendars) echo '{"calendars": [{"id": "home", "name": "Home", "color": "#fff", "read_only": false, "events": 0}]}' ;;
    events) printf '{"from": "%s", "to": "%s", "events": []}\n' "${@: -2:1}" "${@: -1}" ;;
    add) cat >> "$(dirname "$0")/added"; sleep "$(cat "$(dirname "$0")/slow" 2>/dev/null || echo 0)"; echo '{"uid": "x", "calendar_name": "Home", "title": "saved", "when": "", "synced": true}' ;;
    *) echo '{}' ;;
esac
'''


class CalendarDraft(draftapp.Forms, draftapp.Base):
    name = "calendar"
    fields = '''
            function type(text: string): void { win.newEvent(win.day); editor.typed[0].text = text; editor.typed[7].text = "a note" }
            function read(): string { return JSON.stringify({ ready: win.loaded, open: editor.shown, text: editor.typed[0].text,
                more: editor.typed[7].text, error: editor.error }) }
            function blank(): void { win.newEvent(win.day) }
            function save(): void { editor.save() }
            function drop(): void { editor.close() }'''
    said = "a note"
    opens = "win.newEvent(win.day)"

    def make(self):
        top = self.plugin("calendar")
        (top / "bin").unlink()
        (top / "bin").mkdir()
        (top / "bin/calendar").write_text(CALENDAR)
        (top / "bin/calendar").chmod(0o755)
        self.probe()

    def test_a_new_event_does_not_go_over_the_one_just_back(self):
        self.start()
        self.ipc("type", "just back")
        self.on_disk("just back")
        self.kill()
        self.start()
        self.assertTrue(draftapp.until(lambda: self.read().get("text") == "just back"), self.log())
        self.ipc("blank")
        time.sleep(1.5)
        self.assertEqual(self.read()["text"], "just back")
        self.on_disk("just back")

    def test_closed_while_it_is_being_saved(self):
        bin_ = self.app.parent / "bin"
        (bin_ / "slow").write_text("2")
        self.start()
        self.ipc("type", "being saved")
        self.on_disk("being saved")
        self.ipc("save")
        self.assertTrue(draftapp.until((bin_ / "added").exists))
        self.ipc("quit", target="leave")
        self.proc.wait(10)
        self.assertEqual(self.disk(), [], "added once, it isn't offered again")
        # Killed meanwhile: it may be there or not, and the editor says so
        (bin_ / "slow").write_text("9")
        self.start()
        self.ipc("type", "being saved")
        self.ipc("save")
        self.on_disk('"saving": true')
        self.kill()
        self.start()
        self.assertTrue(draftapp.until(lambda: "look whether" in self.read().get("error", "")), self.log())

    def test_a_reload_as_it_closes_still_closes_it(self):
        # A task landing in the checkout reloads the app: closed while an event was being saved, it stayed open (#5075)
        bin_ = self.app.parent / "bin"
        (bin_ / "slow").write_text("9")
        self.start()
        self.ipc("type", "being saved")
        self.ipc("save")
        self.assertTrue(draftapp.until((bin_ / "added").exists))
        self.ipc("quit", target="leave")
        self.ipc("reload")
        self.proc.wait(20)
        self.assertIn("Reloading configuration", self.log())
        self.on_disk('"saving": true')
        self.start()
        self.assertTrue(draftapp.until(lambda: "look whether" in self.read().get("error", "")), self.log())
        self.assertEqual(self.read()["text"], "being saved")
        self.no_errors()

    def test_a_reload_as_it_closes_says_when_the_disk_fails(self):
        bin_ = self.app.parent / "bin"
        (bin_ / "slow").write_text("9")
        told = self.root / "told"
        (bin_ / "notify-send").write_text(f'#!/bin/bash\necho "$*" >> "{told}"\n')
        (bin_ / "notify-send").chmod(0o755)
        self.env["PATH"] = f"{bin_}:{self.env['PATH']}"
        # A file where the drafts' folder goes: nothing can be kept
        drafts = self.root / "home/state/nightdrive/drafts"
        drafts.mkdir(parents=True)
        (drafts / "calendar").write_text("")
        self.start()
        self.ipc("type", "nowhere to go")
        self.ipc("save")
        self.assertTrue(draftapp.until((bin_ / "added").exists))
        self.ipc("quit", target="leave")
        self.ipc("reload")
        self.proc.wait(20)
        self.assertTrue(draftapp.until(told.exists), self.log())
        self.assertIn("What you were writing is lost", told.read_text())


if __name__ == "__main__":
    unittest.main()
