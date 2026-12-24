#!/usr/bin/env python3
"""An episode's sound (#5740): played through ffmpeg to nowhere, from a made-up server that breaks off, has no pieces or
leads elsewhere; downloaded, and taken away once it isn't needed; and a cover.

    .github/ci/check.py --test plugins/podcasts/lib/media_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import podcasts_test  # noqa: E402
from testfeeds import item  # noqa: E402

SOUNDS = {}
# play.py, trying a server again at once
SOON = "import sys; sys.path.insert(0, sys.argv.pop(1)); import play, relay; relay.WAITS = (0, .05, .05); play.main()"


def sound(secs, kind="mp3"):
    """A tone of so many seconds."""
    if (secs, kind) not in SOUNDS:
        form = {"mp3": ["-b:a", "64k", "-f", "mp3"], "m4a": ["-c:a", "aac", "-f", "ipod"],
                "fast": ["-c:a", "aac", "-movflags", "+faststart", "-f", "ipod"]}[kind]
        out = os.path.join(tempfile.gettempdir(), "podcasts-%d.%s" % (os.getpid(), kind))
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=%s" % secs, *form, out], check=True)
        SOUNDS[secs, kind] = Path(out).read_bytes()
        Path(out).unlink()
    return SOUNDS[secs, kind]


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class SoundCase(podcasts_test.Case):
    def setUp(self):
        super().setUp()
        self.pod.env["NIGHTDRIVE_PODCASTS_SILENT"] = "1"
        self.url = self.feeds.url + "/one.mp3"
        self.feeds.files["/one.mp3"] = sound(3)
        self.bread = self.feeds.put("bread", item("b3", 1, url=self.url), item("b2", 5))
        self.pod("subscribe", self.bread)
        self.one, self.two = [e["id"] for e in self.pod("new")]
        self.file = Path(self.home, ".cache/nightdrive/podcasts/episodes", self.one)

    def play(self, start=0, ep=None):
        out = subprocess.run([sys.executable, "-c", SOON, str(LIB), ep or self.one, str(start)], env=self.pod.env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stderr, "")
        return [json.loads(line) for line in out.stdout.splitlines()]


class PlayTest(SoundCase):
    def test_to_its_end(self):
        began = time.monotonic()
        said = self.play()
        self.assertGreater(time.monotonic() - began, 2.5)
        self.assertEqual(said[-1], {"end": True})
        self.assertAlmostEqual(next(x["secs"] for x in said if "secs" in x), 3, delta=0.3)
        ats = [x["at"] for x in said if "at" in x]
        self.assertEqual(ats, sorted(ats))
        self.assertAlmostEqual(ats[-1], 3, delta=0.5)

    def test_from_the_middle(self):
        self.feeds.files["/one.mp3"] = sound(600)
        p = subprocess.Popen([sys.executable, str(LIB / "play.py"), self.one, "500"], env=self.pod.env,
                             stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        first = next(x for x in map(json.loads, p.stdout) if "at" in x)
        self.assertAlmostEqual(first["at"], 500.5, delta=1)
        kids = Path("/proc/%d/task/%d/children" % (p.pid, p.pid)).read_text().split()
        self.assertEqual(len(kids), 1)
        p.kill()                # as the window pauses it: ffmpeg must not play on alone
        p.wait()
        end = time.monotonic() + 5
        while Path("/proc", kids[0]).exists() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(Path("/proc", kids[0]).exists())
        # It asked for the piece it needed, not for the eight minutes before it
        starts = [int(r[6:].partition("-")[0]) for _, r in self.feeds.ranges]
        self.assertGreater(max(starts), len(sound(600)) * 0.7)

    def test_a_break_goes_on(self):
        self.feeds.cuts["/one.mp3"] = [9000, 5000]
        self.assertEqual(self.play()[-1], {"end": True})
        self.assertIn(("/one.mp3", "bytes=9000-"), self.feeds.ranges)

    def test_a_break_with_the_whole_file_only(self):
        self.feeds.whole.add("/one.mp3")
        self.feeds.cuts["/one.mp3"] = [9000]
        said = self.play()
        self.assertEqual(said[-1], {"end": True})
        self.assertAlmostEqual([x["at"] for x in said if "at" in x][-1], 3, delta=0.5)

    def test_cut_off_isnt_heard(self):
        self.feeds.files["/one.mp3"] = sound(60)
        self.feeds.cuts["/one.mp3"] = [20000] + [0] * 20
        said = self.play()
        self.assertIn("error", said[-1])
        self.assertNotIn({"end": True}, said)

    def test_read_whole_and_not_heard(self):
        # Its index says how long it is and there is next to no sound: ffmpeg plays the silence after it and says all is well
        whole = sound(60, "fast")
        self.feeds.files["/one.mp3"] = whole[:whole.index(b"mdat") + 200]
        for start in (0, 30):
            self.assertIn("error", self.play(start)[-1])

    def test_broken_off_in_the_file_itself(self):
        whole = sound(60, "fast")
        at = whole.index(b"mdat")
        self.feeds.files["/one.mp3"] = whole[:at + (len(whole) - at) // 20]     # 3 s of 60
        self.assertIn("error", self.play()[-1])

    def test_what_isnt_sound(self):
        self.feeds.files["/one.mp3"] = b"#EXTM3U\n#EXTINF:5,\nfile:///etc/hostname\n"
        self.assertIn("error", self.play()[-1])
        del self.feeds.files["/one.mp3"]
        self.assertEqual(self.play()[-1], {"error": "HTTP 404"})

    def test_the_local_network_is_closed(self):
        # The same address in a podcast that isn't one of the local network's own, as one listened to before subscribing
        self.pod("now", self.one)
        self.pod("unsubscribe", "bread")
        self.assertEqual(self.play()[-1], {"end": True}, "its feed was given here")
        Path(self.home, ".local/state/nightdrive/podcasts/feeds.json").unlink()     # as in what another device brought
        self.assertEqual(self.play()[-1], {"error": "A local address"})
        self.assertIn("A local address", self.error("download", self.one))


class DownloadTest(SoundCase):
    def test_by_hand_until_heard(self):
        d = self.pod("download", self.one)
        self.assertEqual(d["bytes"], len(sound(3)))
        self.assertEqual(self.file.read_bytes(), sound(3))
        self.assertEqual([e["title"] for e in self.pod("downloads")], ["Episode b3"])
        self.feeds.files.clear()                # played from here
        self.assertEqual(self.play(2)[-1], {"end": True})
        self.assertEqual(list(self.pod("view")["downloads"]), [self.one])
        self.pod("played", self.one)
        self.assertEqual(self.pod("view")["downloads"], {})
        self.assertFalse(self.file.exists())

    def test_from_up_next_while_there(self):
        self.pod("queue", "add", self.one)
        self.pod("download", self.one, "--queued")
        self.assertEqual(list(self.pod("view")["downloads"]), [self.one])
        self.pod("now", self.one)               # out of Up Next, but it plays
        self.assertEqual(list(self.pod("view")["downloads"]), [self.one])
        self.pod("now", "--none")
        self.assertEqual(self.pod("view")["downloads"], {})

    def test_removed_and_broken(self):
        self.pod("download", self.one)
        self.pod("download", self.one, "--remove")
        self.assertFalse(self.file.exists())
        self.feeds.cuts["/one.mp3"] = [3000]
        self.assertIn("connection was lost", self.error("download", self.one))
        self.assertEqual([p.name for p in self.file.parent.iterdir()], [])

    def test_heard_before_it_was_downloaded(self):
        self.pod("played", self.one)
        self.pod("download", self.one)
        self.assertEqual(list(self.pod("view")["downloads"]), [self.one], "to hear it again")
        self.pod("played", self.one)
        self.assertEqual(self.pod("view")["downloads"], {})

    def test_marked_heard_by_a_clock_ahead(self):
        p = Path(self.home, ".local/share/nightdrive/podcasts/places", self.one + ".json")
        self.pod("played", self.one)
        d = json.loads(p.read_text())
        p.write_text(json.dumps({**d, "at": d["at"] + 120000}))
        self.pod("download", self.one)
        self.assertEqual(list(self.pod("view")["downloads"]), [self.one])

    def test_heard_while_it_came(self):
        code = ("import sys; sys.path.insert(0, %r); import time, changes, episodes, media\n"
                "real = media.reply\n"
                "def reply(*a):\n    time.sleep(.01); changes.played(a[0]); return real(*a)\n"
                "media.reply = reply; media.download(episodes.find(%r))" % (str(LIB), self.one))
        subprocess.run([sys.executable, "-c", code], env=self.pod.env, check=True, timeout=30)
        self.assertEqual(self.pod("view")["downloads"], {})

    def test_its_podcast_gone(self):
        self.pod("download", self.one)
        self.pod("unsubscribe", "bread")
        self.pod("download", self.one, "--remove")
        self.assertFalse(self.file.exists())


class LocalTest(SoundCase):
    def test_a_public_feed_stays_out_of_the_network(self):
        """Its name answering with an address in this network later opens nothing there."""
        code = ("import sys, json; sys.path.insert(0, %r); import covers, known, media, store, web\n"
                "pid = %r; s = store.read('subs/%%s.json' %% pid); s['feed'] = 'http://evil.example/feed'; store.write('subs/%%s.json' %% pid, s)\n"
                "known.keep_feed(pid, s['feed'], False); web.net.is_local = lambda url: True\n"
                "print(json.dumps([media.from_local(pid + '/x'), sorted(covers.local_ones(), key=str)]))" % (str(LIB), self.one.partition("/")[0]))
        r = subprocess.run([sys.executable, "-c", code], env=self.pod.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(json.loads(r.stdout or "0"), [False, []], r.stderr)


class CoverTest(SoundCase):
    PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20

    def covers(self, *urls):
        out = self.pod.run("covers", *urls).stdout
        return {d["url"]: d["path"] for d in map(json.loads, out.splitlines())}

    def test_kept(self):
        near, far = self.feeds.url + "/c.png", self.feeds.url + "/other.png"
        self.feeds.pages.update({"/c.png": self.PNG, "/other.png": self.PNG})
        page = self.feeds.pages["/bread.xml"]
        self.feeds.pages["/bread.xml"] = page.replace(b"https://cdn.example.com/cover.jpg", near.encode())
        self.pod("fetch")
        got = self.covers(near, far)
        self.assertEqual(Path(got[near]).read_bytes(), self.PNG)
        self.assertEqual(got[far], "")          # no feed of the local network has it
        self.feeds.pages.clear()
        self.assertEqual(self.covers(near), {near: got[near]})

    def test_offline_it_is_for_later(self):
        gone = "http://nowhere.invalid/c.png"
        self.assertEqual(self.covers(gone), {gone: None})


if __name__ == "__main__":
    unittest.main()
