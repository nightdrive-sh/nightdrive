"""The Podcasts window offscreen on the made-up shelf (lib/sample.py), for its tests: played to nowhere, from a server of
their own. The shelf is laid out once, and each window gets a copy."""
import atexit
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/podcasts/lib")]
import appkeys  # noqa: E402
import sample  # noqa: E402
import testfeeds  # noqa: E402

FOLDER = "plugins/podcasts/app"
STAYS = ("cli.py watch", "play.py", "mpris.py")     # commands that run as long as the window, or the sound, does
SECS = 60                               # the made-up episodes' sound
READY = appkeys.available() and shutil.which("ffmpeg")
shelf = None


def made():
    """(the server, the shelf's home, its Listener), the same for every window."""
    global shelf
    if not shelf:
        feeds = testfeeds.Feeds()
        home = tempfile.mkdtemp(prefix="podcasts-shelf-")
        atexit.register(shutil.rmtree, home, ignore_errors=True)
        sound = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=%d" % SECS, "-b:a", "32k", "-f", "mp3", "-"],
                               capture_output=True, check=True, timeout=60).stdout
        shelf = feeds, home, sample.fill(home, feeds, sound)
    return shelf


def fill(home, env):
    feeds, whole, _ = made()
    shutil.copytree(whole, home, dirs_exist_ok=True, symlinks=True)
    # Claude, for For you: it names the one podcast not subscribed to
    testfeeds.fake_claude(Path(home) / "claude-bin", ("Moss and Lichen", "Green Hour", "Slow and close to the ground."))
    env["PATH"] = "%s/claude-bin:%s" % (home, env.get("PATH") or "/usr/bin:/bin")
    env.update(NIGHTDRIVE_PODCASTS_TEST_LOCAL="1", NIGHTDRIVE_PODCASTS_SILENT="1", NIGHTDRIVE_PODCASTS_DIRECTORY=feeds.url, NIGHTDRIVE_HOST="desk")


class App(appkeys.App):
    """Its state has what the window says of itself too, as "pod"."""

    def press(self, *chords, **how):
        s = super().press(*chords, **how)
        if s:
            try:
                s["pod"] = json.loads(self.inside("podcasts", "state") or "")
            except ValueError:
                return {}               # it quit after answering the key
        return s


def window():
    """One on the shelf, with its data. s["pod"] of its state is what the tests look at."""
    app = App(FOLDER, fill, stays=STAYS)
    app.until(lambda s: s["pod"]["ready"])
    return app


FERRY, MOON, BREAD, ATLAS = "The last wooden ferry", "Why the Moon is leaving us", "Is it done yet?", "The atlas with a missing sea"


@unittest.skipUnless(READY, "needs Quickshell (qs) and ffmpeg")
class Case(unittest.TestCase):
    """A window for each test, and the command beside it. The files are read through the command, as another program or
    the Hub's sync would."""

    def setUp(self):
        self.feeds, _, listener = made()
        self.eps = listener.eps
        self.app = window()
        self.addCleanup(self.app.close)

    def cli(self, *args, host="desk"):
        """The command in the window's home, as this device or as another whose change a sync brought."""
        r = subprocess.run([sys.executable, str(ROOT / "plugins/podcasts/lib/cli.py"), *args, "--json"],
                           env={**self.app.env, "NIGHTDRIVE_HOST": host}, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def until(self, test, seconds=30):
        s = self.app.until(lambda s: test(s["pod"]), seconds)["pod"]
        self.assertTrue(test(s), s)
        return s

    def place(self, title):
        return next(e["place"] for e in self.cli("new") if e["title"] == title)
