#!/usr/bin/env python3
"""A contact being edited in Contacts outlives its window (#5048):
`.github/ci/check.py --test plugins/contacts/app/draft_test.py`."""
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


CARDS = r'''
import json
person = {"id": "a/1", "uid": "1", "account": "a", "name": "Ada Test", "sort": "Ada Test", "given": "Ada", "family": "Test",
          "nickname": "", "org": "", "company": "", "title": "", "birthday": "", "note": "", "photo": "", "phones": [],
          "emails": [], "urls": [], "addresses": []}
print(json.dumps({"sortBy": "first", "accounts": [{"id": "a", "name": "iCloud", "count": 1}], "groups": [],
                  "contacts": [person], "people": [dict(person, ids=["a/1"], accounts=["a"])]}))
'''


class ContactsDraft(draftapp.Forms, draftapp.Base):
    name = "contacts"
    fields = '''
            function type(text: string): void { win.edit(); editor.draft.note = text }
            function read(): string { return JSON.stringify({ ready: win.loaded, open: win.editing, text: win.editing ? editor.draft.note : "",
                more: win.editing ? editor.draft.given : "" }) }
            function blank(): void { win.edit() }
            function save(): void { win.saved("a/1") }
            function drop(): void { win.endEdit() }'''
    said = "Ada"
    settle = 1.2        # ContactsKeep.tick
    opens = "win.newContact()"

    def make(self):
        top = self.plugin("contacts")
        (top / "lib").unlink()
        shutil.copytree(draftapp.REPO / "plugins/contacts/lib", top / "lib")
        (top / "lib/cards.py").write_text(CARDS)
        self.probe()

    def test_a_reload_whose_first_read_is_late(self):
        self.start()
        self.ipc("type", "the read is late")
        self.on_disk("the read is late")
        cards = self.app.parent / "lib/cards.py"
        cards.write_text("import time; time.sleep(7)\n" + cards.read_text())
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: self.after_reload().get("text") == "the read is late"), self.log())
        time.sleep(1.5)
        self.on_disk("the read is late")


if __name__ == "__main__":
    unittest.main()
