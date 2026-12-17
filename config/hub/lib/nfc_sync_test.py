"""Files named on a Mac (Unicode NFD) between two devices through a Hub that takes only NFC (nfc.py, #4566): a task's
attachment, a note and its picture, an Inbox message's file and a recording arrive under their NFC names, what names
them follows, and a file that has the name already stays. The same scenarios run against the real Hub in e2e_test.py.

    .github/ci/check.py --test config/hub/lib/nfc_sync_test.py
"""
import json
import os
import subprocess
import sys
import unicodedata
import unittest
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import testhub  # noqa: E402
from inbox_sync_test import M1, Inbox  # noqa: E402
from notes_sync_test import Notes  # noqa: E402
from recorder_sync_test import Recordings, wav  # noqa: E402

TASKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/tasks/lib/cli.py")
NFC = unicodedata.normalize("NFC", "Näyttökuva 2026-12-07 kello 12.41.48.png")
NFD = unicodedata.normalize("NFD", NFC)
NFC2 = NFC.replace(".png", " 2.png")


def nfd(text):
    return unicodedata.normalize("NFD", text)


class Scenarios:
    """The scenarios, for any Hub: a subclass gives start_hub() -> (url, stop)."""

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join(self):
        """Both joined, b after a; nothing refused, and nothing left to rename the second time."""
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        for rep in self.a.status()["collections"].values():
            self.assertEqual(rep["skipped"], {})
        for rep in self.a.sync()["collections"].values():
            self.assertEqual((rep["respelled"], rep["sent"], rep["skipped"]), ({}, 0, {}))

    def text(self, device, rel):
        return device.read(rel).replace("\r\n ", "")

    def task(self, description, uid="t1"):
        self.a.add("home", "Look", uid=uid)
        self.a.write("home/%s.ics" % uid, devices.vtodo(uid, "Look", "DESCRIPTION:%s\r\n" % description))

    def test_attached_in_tasks_it_is_nfc_at_once(self):
        self.a.add("home", "Look", uid="t1")
        shot = os.path.join(self.a.home, NFD)
        with open(shot, "w") as f:
            f.write("picture")
        r = subprocess.run([sys.executable, TASKS, "attach", "--json", "t1", shot], capture_output=True,
                           text=True, env=dict(self.a.env, NIGHTDRIVE_TASKS_NO_SIGNALS="1"), timeout=60)
        self.assertEqual(json.loads(r.stdout)["attached"], [NFC], r.stderr)
        self.join()
        self.assertEqual(self.b.read("home/t1.files/" + NFC), "picture")

    def test_an_attachment_there_already(self):
        self.task("See %s\\, or file:///x/t1.files/%s" % (NFD, quote(NFD)))
        self.a.add("home", "Other", uid="t2")
        self.a.write("home/t2.ics", devices.vtodo("t2", "Other", "DESCRIPTION:/x/home/t1.files/%s\r\n" % NFD))
        self.a.write("home/t1.files/" + NFD, "picture")
        self.join()
        self.assertEqual(self.b.files(), self.a.files())
        self.assertEqual(self.b.read("home/t1.files/" + NFC), "picture")
        self.assertIsNone(self.a.read("home/t1.files/" + NFD))
        self.assertIn("See %s\\, or file:///x/t1.files/%s\r\n" % (NFC, quote(NFC)), self.text(self.b, "home/t1.ics"))
        self.assertIn("/x/home/t1.files/%s\r\n" % NFC, self.text(self.b, "home/t2.ics"))

    def test_a_taken_name_keeps_both(self):
        self.task("New %s and old %s" % (NFD, NFC))
        self.a.write("home/t1.files/" + NFD, "new")
        self.a.write("home/t1.files/" + NFC, "old")
        self.join()
        self.assertEqual(self.b.read("home/t1.files/" + NFC), "old")
        self.assertEqual(self.b.read("home/t1.files/" + NFC2), "new")
        self.assertIn("New %s and old %s\r\n" % (NFC2, NFC), self.text(self.b, "home/t1.ics"))

    def test_a_name_taken_on_the_hub_keeps_both(self):
        self.a.add("home", "Look", uid="t1")
        self.join()
        self.b.write("home/t1.files/" + NFC, "theirs")
        self.b.sync()
        self.a.write("home/t1.files/" + NFD, "ours")
        self.a.sync()
        self.b.sync()
        for d in (self.a, self.b):
            self.assertEqual(d.read("home/t1.files/" + NFC), "theirs")
            self.assertEqual(d.read("home/t1.files/" + NFC2), "ours")

    def test_notes_in_a_folder_from_a_mac(self):
        na, nb = Notes(self.a), Notes(self.b)
        pic = nfd("Työpöytä.png")
        folder = nfd("Äiti")
        na.write(folder + "/" + nfd("Kesä.md"), "# Kesä\n\n![](%s)\n" % pic)
        na.write(folder + "/" + pic, "picture")
        na.write(folder + "/lasku.pdf", "stays here")
        na.write("Plan.md", "![a](%s/%s)\n![b](https://x.fi/%s)\n" % (folder, pic, pic))
        self.join()
        self.assertEqual(sorted(nb.files()), ["Plan.md", "Äiti/Kesä.md", "Äiti/Työpöytä.png"])
        self.assertEqual(nb.read("Äiti/Kesä.md"), "# Kesä\n\n![](Työpöytä.png)\n")
        self.assertEqual(nb.read("Plan.md"), "![a](Äiti/Työpöytä.png)\n![b](https://x.fi/%s)\n" % pic)
        self.assertEqual(sorted(os.listdir(na.root)), ["Plan.md", "Äiti"])
        self.assertIn("lasku.pdf", os.listdir(os.path.join(na.root, "Äiti")))

    def test_an_inbox_message_and_its_history(self):
        ia, ib = Inbox(self.a), Inbox(self.b)
        ia.post(M1, "Look", {NFD: b"picture"}, body="See " + NFD)
        history = os.path.join(ia.root, M1, "history")
        os.makedirs(history)
        with open(os.path.join(history, "1.json"), "w") as f:
            json.dump(ia.msg(M1), f)
        self.join()
        self.assertEqual(ib.files(M1), sorted([NFC, "message.json"]))
        self.assertEqual(ib.msg(M1)["attachments"][0]["name"], NFC)
        self.assertEqual(ib.msg(M1)["body"], "See " + NFC)
        with open(os.path.join(history, "1.json")) as f:
            self.assertEqual(json.load(f)["attachments"][0]["name"], NFC)      # or revert would delete the file

    def test_a_recording_with_its_transcript_and_export(self):
        ra, rb = Recordings(self.a), Recordings(self.b)
        ra.save("Pöytä", wav("old"))
        ra.save(nfd("Pöytä"), wav("new"), "words")
        with open(os.path.join(ra.root, nfd("Pöytä.mp3")), "w") as f:
            f.write("export")
        self.join()
        self.assertEqual(rb.names(), ["Pöytä (2).txt", "Pöytä (2).wav", "Pöytä.wav"])
        self.assertEqual(rb.read("Pöytä (2).wav"), wav("new"))
        self.assertEqual(rb.read("Pöytä.wav"), wav("old"))
        self.assertIn("Pöytä (2).mp3", ra.names())


class NfcSyncTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        self.hub = testhub.TestHub()
        return self.hub.url, self.hub.stop


if __name__ == "__main__":
    unittest.main()
