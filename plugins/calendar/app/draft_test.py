#!/usr/bin/env python3
"""An event being written in Calendar's editor outlives its window (#5048):
`.github/ci/check.py --test plugins/calendar/app/draft_test.py`."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


CALENDAR = r'''#!/bin/bash
case "$1" in
    calendars) echo '{"calendars": [{"id": "home", "name": "Home", "color": "#fff", "read_only": false, "events": 0}]}' ;;
    events) printf '{"from": "%s", "to": "%s", "events": []}\n' "${@: -2:1}" "${@: -1}" ;;
    add) cat >/dev/null; echo '{"uid": "x", "calendar_name": "Home", "title": "saved", "when": "", "synced": true}' ;;
    *) echo '{}' ;;
esac
'''


class CalendarDraft(draftapp.Forms, draftapp.Base):
    name = "calendar"
    fields = '''
            function type(text: string): void { win.newEvent(win.day); editor.typed[0].text = text; editor.typed[7].text = "a note" }
            function read(): string { return JSON.stringify({ ready: win.loaded, open: editor.shown, text: editor.typed[0].text,
                more: editor.typed[7].text }) }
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


if __name__ == "__main__":
    unittest.main()
