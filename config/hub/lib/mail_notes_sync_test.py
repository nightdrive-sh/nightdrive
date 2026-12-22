"""Mail's notes between two devices through a Hub (mail_notes_rule.py, #5672): each device a throwaway home whose notes
Mail's own mailnotes.py writes, the Hub in memory (testhub.py; the real one in e2e_test.py). A note written, edited
and deleted on one shows so on the other; one edited on both keeps both texts, once; the files stay mode 600; a file
that isn't a note is neither sent nor taken; a computer without Mail gets none.

    .github/ci/check.py --test config/hub/lib/mail_notes_sync_test.py
"""
import json
import os
import stat
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import manifest as mf  # noqa: E402
import testhub  # noqa: E402

MAILNOTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/mail/lib/mailnotes.py")
N1, N2 = "20261222-120000-0000000a", "20261222-130000-0000000b"
MESSAGE = "invoice@example.com"


class Notes:
    """A device's notes, through Mail's command (restore writes a new one: add asks notmuch for the message)."""

    def __init__(self, device):
        self.device = device
        self.folder = os.path.join(device.home, ".local/share/nightdrive/mail-notes")

    def cmd(self, *args, data=None):
        r = subprocess.run([sys.executable, MAILNOTES, args[0], "--json", *args[1:]], env=self.device.env,
                           capture_output=True, text=True, timeout=30, input=data)
        if r.returncode:
            raise AssertionError("mailnotes %s failed: %s%s" % (" ".join(args), r.stdout, r.stderr))
        return json.loads(r.stdout)

    def new(self, note, text, message=MESSAGE, **more):
        at = "2026-12-22T%s:00:00+02:00" % note[9:11]
        self.cmd("restore", data=json.dumps({"id": note, "message": message, "text": text, "created": at, "updated": at,
                                             **more}))

    def all(self):
        return self.cmd("list")["notes"]

    def texts(self):
        return sorted(n["text"] for n in self.all())

    def file(self, note):
        return os.path.join(self.folder, note + ".json")

    def put(self, note, data):
        with open(self.file(note), "wb") as f:
            f.write(data)


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


class Scenarios:
    """The scenarios, for any Hub: a subclass gives start_hub() -> (url, stop)."""

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.na, self.nb = Notes(self.a), Notes(self.b)
        for d in (self.a, self.b):      # Mail is on, as the desktop's list says
            cache = os.path.join(d.home, ".cache/nightdrive")
            os.makedirs(cache)
            with open(os.path.join(cache, "plugins"), "w") as f:
                f.write("mail\ntasks\n")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join(self):
        self.a.run("join", self.url)
        self.b.run("join", self.url)

    def round(self):
        """Both synced until each has the other's changes. Returns a's last report for the notes."""
        self.a.sync()
        self.b.sync()
        return self.a.sync()["collections"]["mail-notes"]

    def hub_put(self, note, body, version=0):
        hub = hubclient.Client(self.url)
        try:
            hub.put("mail-notes", note + ".json", body, version, mf.data_hash(body))
        finally:
            hub.close()

    def test_a_note_written_edited_and_deleted_on_one_is_so_on_the_other(self):
        self.na.new(N1, "paid 22.12.", later="a field of a newer Mail")
        self.join()
        self.assertEqual(self.na.all(), self.nb.all())
        self.assertEqual(self.nb.all()[0]["message"], MESSAGE)
        self.assertEqual((mode(self.nb.folder), mode(self.nb.file(N1))), (0o700, 0o600))
        base = os.path.join(self.b.home, ".local/state/nightdrive/hub/base/mail-notes", N1 + ".json")
        self.assertEqual(mode(base), 0o600)
        self.nb.cmd("edit", N1, "paid 23.12.")
        self.b.sync()
        self.a.sync()
        self.assertEqual(self.na.all(), self.nb.all())
        self.assertEqual(self.na.texts(), ["paid 23.12."])
        # The last note deleted: gone on both, not held as a folder that went missing
        self.na.cmd("delete", N1)
        self.a.sync()
        self.b.sync()
        self.assertEqual(self.nb.all(), [])
        self.assertFalse(os.path.exists(self.nb.file(N1)))

    def test_notes_of_two_computers_on_one_message_are_both_there(self):
        self.na.new(N1, "from a")
        self.nb.new(N2, "from b")
        self.join()
        rep = self.round()
        self.assertEqual(self.na.texts(), ["from a", "from b"])
        self.assertEqual(self.nb.texts(), ["from a", "from b"])
        self.assertEqual(rep["skipped"], {})

    def test_one_note_edited_on_both_keeps_both_texts_once(self):
        self.na.new(N1, "old")
        self.join()
        self.na.cmd("edit", N1, "from a")
        self.nb.cmd("edit", N1, "from b")
        self.round()
        for _ in range(2):      # and once more: settled, no copy of a copy
            self.assertEqual(self.na.texts(), ["from a", "from b"])
            self.assertEqual(self.na.all(), self.nb.all())
            self.assertEqual({n["message"] for n in self.na.all()}, {MESSAGE})
            self.assertEqual({mode(self.nb.file(n["id"])) for n in self.nb.all()}, {0o600})
            self.round()

    def test_the_same_edit_on_both_is_one_note(self):
        self.na.new(N1, "old")
        self.join()
        self.na.cmd("edit", N1, "paid")
        self.nb.cmd("edit", N1, "paid")
        self.round()
        self.assertEqual(self.na.texts(), ["paid"])
        self.assertEqual(self.na.all(), self.nb.all())

    def test_an_edit_undone_on_one_gives_way_to_the_others(self):
        self.na.new(N1, "old")
        self.join()
        self.na.cmd("edit", N1, "from a")
        self.nb.cmd("edit", N1, "slip")
        self.nb.cmd("edit", N1, "old")
        self.nb.put(N1, json.dumps({**self.nb.all()[0], "updated": "2026-12-31T12:00:00+02:00"}).encode())
        self.round()
        self.assertEqual(self.na.texts(), ["from a"])
        self.assertEqual(self.na.all(), self.nb.all())

    def test_an_edit_beats_a_deletion(self):
        self.na.new(N1, "old")
        self.join()
        self.na.cmd("delete", N1)
        self.nb.cmd("edit", N1, "still needed")
        self.round()
        self.assertEqual(self.na.texts(), ["still needed"])
        self.assertEqual(self.nb.texts(), ["still needed"])

    def test_a_file_that_isnt_a_note_stays_where_it_is(self):
        self.na.new(N1, "good")
        self.join()
        self.na.put(N1, b'{"id": "cut o')
        self.na.new(N2, "another")
        rep = self.a.sync()["collections"]["mail-notes"]
        self.assertIn("not sent", rep["skipped"].get(N1 + ".json", ""))
        self.b.sync()
        self.assertEqual(self.nb.texts(), ["another", "good"])

    def test_the_hubs_file_that_isnt_a_note_isnt_taken(self):
        self.na.new(N1, "good")
        self.join()
        whole = json.dumps({**self.na.all()[0], "id": N2, "text": "TEXT"})
        self.hub_put(N2, whole.replace("TEXT", "\\ud800").encode())     # half a character: Mail couldn't list it
        self.hub_put("20261222-140000-0000000c", whole.encode())        # another note's id in it
        far = {**self.na.all()[0], "id": "20261222-150000-0000000d", "created": "0001-01-01T00:00:00+14:00"}
        self.hub_put(far["id"], json.dumps(far).encode())               # a time no zone can show
        rep = self.b.sync()["collections"]["mail-notes"]
        self.assertEqual(len(rep["skipped"]), 3, rep["skipped"])
        self.assertEqual(self.nb.texts(), ["good"])

    def version(self, note):
        hub = hubclient.Client(self.url)
        try:
            return hub.get("mail-notes", note + ".json").version
        finally:
            hub.close()

    def test_a_note_edited_here_goes_over_the_hubs_broken_one(self):
        self.na.new(N1, "good")
        self.join()
        self.hub_put(N1, b'{"id": "cut o', self.version(N1))
        self.na.cmd("edit", N1, "edited")
        self.round()
        for notes in (self.na, self.nb):
            self.assertEqual([(n["id"], n["text"]) for n in notes.all()], [(N1, "edited")])

    def test_a_note_deleted_here_goes_though_the_hubs_is_broken(self):
        self.na.new(N1, "good")
        self.join()
        self.hub_put(N1, b'{"id": "cut o', self.version(N1))
        self.na.cmd("delete", N1)
        self.round()
        self.assertFalse(os.path.exists(self.na.file(N1)))
        self.assertEqual(self.nb.all(), [])

    def test_a_text_kept_before_and_edited_since_is_kept_again(self):
        self.na.new(N1, "old")
        self.join()
        self.na.cmd("edit", N1, "from a")
        self.nb.cmd("edit", N1, "T")
        self.round()
        copy = next(n["id"] for n in self.nb.all() if n["text"] == "T")
        self.nb.cmd("edit", copy, "T changed")
        self.b.sync()
        self.round()
        self.nb.cmd("edit", N1, "T")
        self.na.cmd("edit", N1, "a again")
        self.round()
        self.assertEqual(self.nb.texts(), ["T", "T changed", "a again"])
        self.assertEqual(self.na.all(), self.nb.all())


class MailNotesSyncTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        hub = testhub.TestHub()
        return hub.url, hub.stop

    def test_a_computer_without_mail_and_the_hubs_ask_copy_get_none(self):
        self.na.new(N1, "private")
        with open(os.path.join(self.b.home, ".cache/nightdrive/plugins"), "w") as f:
            f.write("tasks\n")
        self.join()
        self.assertFalse(os.path.exists(self.nb.folder))
        os.makedirs(self.nb.folder)
        self.b.env["NIGHTDRIVE_HUB_APPS"] = "tasks notes inbox"      # as config/hub/ask/turn.py's child_env
        self.assertNotIn("mail-notes", self.b.sync()["collections"])
        self.assertEqual(os.listdir(self.nb.folder), [])


if __name__ == "__main__":
    unittest.main()
