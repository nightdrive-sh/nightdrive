"""Recorder between two devices through a Hub (recorder_rule.py, sync_big.py, transfer.py, #3400): each device a
throwaway home with ~/Recordings, the Hub in memory (testhub.py). A recording and its transcript travel and the rest
stays; an upload and a download that broke off go on from where they were; a recording deleted elsewhere goes to the
trash; two recordings of one name are both kept; a Hub from before uploads gets them whole. A "big" file is anything
over 1000 bytes here (NIGHTDRIVE_HUB_BIG) and goes in pieces of 4 kB. The scenarios that don't break a connection run
against the real Hub in e2e_test.py too.

    .github/ci/check.py --test config/hub/lib/recorder_sync_test.py
"""
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

BIG = 1000
CHUNK = 4096


def wav(seed, size=20000):
    """Bytes standing for a WAV, different for each seed: the sync doesn't read what is in it."""
    out = b""
    while len(out) < size:
        out += hashlib.sha256(("%s %d" % (seed, len(out))).encode()).digest()
    return b"RIFF" + out[:size - 4]


class Recordings:
    """A device's ~/Recordings, written as Recorder writes it."""

    def __init__(self, device):
        device.env["NIGHTDRIVE_HUB_BIG"] = str(BIG)
        self.home = device.home
        self.root = os.path.join(device.home, "Recordings")
        os.makedirs(self.root, exist_ok=True)       # a recordings folder: this computer syncs Recorder

    def save(self, name, data, transcript=None):
        with open(os.path.join(self.root, name + ".wav"), "wb") as f:
            f.write(data)
        if transcript is not None:
            with open(os.path.join(self.root, name + ".txt"), "w") as f:
                f.write(transcript)

    def read(self, name):
        try:
            with open(os.path.join(self.root, name), "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def names(self):
        return sorted(os.listdir(self.root))

    def trashed(self):
        t = os.path.join(self.home, ".local/share/Trash/files")
        return sorted(os.listdir(t)) if os.path.isdir(t) else []


class Scenarios:
    """The scenarios any Hub passes: a subclass gives start_hub() -> (url, stop)."""

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.ra, self.rb = Recordings(self.a), Recordings(self.b)

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join_both(self):
        self.a.run("join", self.url)
        self.b.run("join", self.url)

    def on_hub(self):
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("recorder", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def test_a_recording_and_its_transcript_travel_and_the_rest_stays(self):
        self.ra.save("Meeting", wav("meeting"), "[00:00] Hello.\n")
        self.ra.save("Short", b"RIFF tiny")      # under BIG: the usual way, whole
        for name, data in (("Meeting.mp3", b"mp3"), ("Next.wav.part", b"half"), (".hidden.wav", b"x")):
            with open(os.path.join(self.ra.root, name), "wb") as f:
                f.write(data)
        session = os.path.join(self.a.home, ".local/state/recorder/session")
        os.makedirs(session)
        with open(os.path.join(session, "piece-001.wav"), "wb") as f:
            f.write(wav("unsaved"))
        self.join_both()
        self.assertEqual(self.on_hub(), ["Meeting.txt", "Meeting.wav", "Short.wav"])
        self.assertEqual(self.rb.names(), ["Meeting.txt", "Meeting.wav", "Short.wav"])
        self.assertEqual(self.rb.read("Meeting.wav"), wav("meeting"))
        self.assertEqual(self.rb.read("Meeting.txt"), b"[00:00] Hello.\n")
        # Nothing waits to be sent on either side afterwards, the big file's hash taken from the cache
        self.assertEqual(self.a.sync()["collections"]["recorder"]["sent"], 0)
        self.assertEqual(self.b.sync()["collections"]["recorder"]["fetched"], 0)

    def test_a_transcript_made_later_follows(self):
        self.ra.save("Talk", wav("talk"))
        self.join_both()
        with open(os.path.join(self.rb.root, "Talk.txt"), "w") as f:
            f.write("made on b\n")
        self.b.sync()
        self.a.sync()
        self.assertEqual(self.ra.read("Talk.txt"), b"made on b\n")

    def test_a_recording_deleted_elsewhere_goes_to_the_trash(self):
        self.ra.save("Old", wav("old"), "text\n")
        self.join_both()
        os.unlink(os.path.join(self.ra.root, "Old.wav"))
        os.unlink(os.path.join(self.ra.root, "Old.txt"))
        self.a.sync()
        self.b.sync()
        self.assertEqual(self.rb.names(), [])
        self.assertEqual(self.rb.trashed(), ["Old.txt", "Old.wav"])

    def test_two_recordings_of_one_name_are_both_kept(self):
        self.ra.save("Standup", wav("a's"), "a's words\n")
        self.a.run("join", self.url)
        self.rb.save("Standup", wav("b's"), "b's words\n")
        self.b.run("join", self.url)
        self.a.sync()
        host = __import__("socket").gethostname().split(".")[0]
        mine = "Standup (%s)" % host
        for r in (self.ra, self.rb):
            self.assertEqual(r.names(), sorted(["Standup.txt", "Standup.wav", mine + ".txt", mine + ".wav"]))
            self.assertEqual(r.read("Standup.wav"), wav("a's"))
            self.assertEqual(r.read("Standup.txt"), b"a's words\n")
            self.assertEqual(r.read(mine + ".wav"), wav("b's"))
            self.assertEqual(r.read(mine + ".txt"), b"b's words\n")


class MemoryHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        self.hub = testhub.TestHub()
        self.hub.mem.chunk = CHUNK
        return self.hub.url, self.hub.stop

    def test_an_upload_that_broke_off_goes_on_where_it_was(self):
        self.ra.save("Long", wav("long", 5 * CHUNK + 100))
        self.b.run("join", self.url)
        self.hub.mem.cut_pieces = 2         # two pieces arrive, the third's connection breaks
        out = self.a.run("join", self.url, ok=False)
        self.assertEqual(self.a.status()["state"], "offline", out.stdout + out.stderr)
        self.assertEqual([o for _, o in self.hub.mem.pieces], [0, CHUNK])
        self.assertEqual(self.on_hub(), [])
        self.hub.mem.cut_pieces = None      # the lid open again
        self.a.sync()
        # Went on from the third piece, not from the start
        self.assertEqual([o for _, o in self.hub.mem.pieces], [i * CHUNK for i in range(6)])
        self.b.sync()
        self.assertEqual(self.rb.read("Long.wav"), wav("long", 5 * CHUNK + 100))

    def test_a_download_that_broke_off_goes_on_where_it_was(self):
        data = wav("long", 5 * CHUNK)
        self.ra.save("Long", data)
        self.join_both()
        self.ra.save("Second", data[::-1])
        self.a.sync()
        self.hub.mem.cut_read = 7000
        self.b.run("sync", "--json", ok=False)
        self.assertEqual(self.b.status()["state"], "offline")
        self.assertIsNone(self.rb.read("Second.wav"))
        self.b.sync()
        self.assertEqual(self.rb.read("Second.wav"), data[::-1])
        self.assertEqual([o for p, o in self.hub.mem.reads if p == "Second.wav"], [0, 7000])
        partial = os.path.join(self.b.home, ".local/state/nightdrive/hub/partial/recorder")
        self.assertEqual(os.listdir(partial), [])

    def test_a_hub_from_before_uploads_gets_them_whole(self):
        self.hub.mem.chunk = None
        self.ra.save("Meeting", wav("meeting"), "words\n")
        self.join_both()
        self.assertEqual(self.hub.mem.pieces, [])
        self.assertEqual(self.rb.read("Meeting.wav"), wav("meeting"))

    def test_a_renamed_recording_isnt_sent_again(self):
        self.ra.save("Untitled", wav("x"))
        self.join_both()
        sent = len(self.hub.mem.pieces)
        os.rename(os.path.join(self.ra.root, "Untitled.wav"), os.path.join(self.ra.root, "Interview.wav"))
        self.a.sync()
        self.b.sync()
        self.assertEqual(len(self.hub.mem.pieces), sent)     # the Hub had its content: the upload starts complete
        self.assertEqual(self.rb.names(), ["Interview.wav"])


if __name__ == "__main__":
    unittest.main()
