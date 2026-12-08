"""downloads.py: the folder it watches, and a real inotify watch on a folder of the test's own (--print, and a bus of
the test's own for a name that isn't UTF-8)."""
import json, os, shutil, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import downloads  # noqa: E402
from testbus import Bus  # noqa: E402


class FolderTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.home, ".config"))

    def tearDown(self):
        shutil.rmtree(self.home)

    def dirs(self, text):
        with open(os.path.join(self.home, ".config/user-dirs.dirs"), "w") as f:
            f.write(text)
        return downloads.download_dir(self.home, {})

    def test_default(self):
        self.assertEqual(downloads.download_dir(self.home, {}), os.path.join(self.home, "Downloads"))

    def test_xdg_user_dirs(self):
        self.assertEqual(self.dirs('# x\nXDG_DOWNLOAD_DIR="$HOME/Lataukset"\n'), os.path.join(self.home, "Lataukset"))
        self.assertEqual(self.dirs('XDG_DOWNLOAD_DIR="/srv/dl"\n'), "/srv/dl")

    def test_turned_off_is_the_default(self):
        self.assertEqual(self.dirs('XDG_DOWNLOAD_DIR="$HOME/"\n'), os.path.join(self.home, "Downloads"))


class WatchTest(unittest.TestCase):
    """The real thing, with inotify: a browser's rename is told at once, and a folder made later is found."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(self.root, "dl")
        self.proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "downloads.py"), "--print",
                                      "--folder", self.folder], stdout=subprocess.PIPE, text=True)
        os.set_blocking(self.proc.stdout.fileno(), False)
        self.out = ""

    def tearDown(self):
        self.proc.kill()
        self.proc.wait()
        self.proc.stdout.close()
        shutil.rmtree(self.root)

    def lines(self, want, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            self.out += self.proc.stdout.read() or ""
            got = [json.loads(x) for x in self.out.splitlines() if x.startswith("{")]
            if len(got) >= want:
                return got
            time.sleep(0.05)
        return [json.loads(x) for x in self.out.splitlines() if x.startswith("{")]

    def test_folder_made_later_then_a_rename(self):
        time.sleep(0.3)                     # it starts, finds no folder and waits on the parent
        os.mkdir(self.folder)
        time.sleep(0.3)
        part = os.path.join(self.folder, "a1b2.pdf.part")
        with open(part, "wb") as f:
            f.write(b"%PDF-1.4 hello")
        os.rename(part, os.path.join(self.folder, "paper.pdf"))
        got = self.lines(1)
        self.assertEqual([(g["t"], g["data"]["name"], g["data"]["size"]) for g in got],
                         [("download.done", "paper.pdf", 14)])


class NotUtf8Test(unittest.TestCase):
    """A name that isn't UTF-8 ended the sensor, its download.done lost (#4684)."""

    def test_it_is_told_and_so_is_the_next(self):
        bus = Bus().start()
        self.addCleanup(bus.stop)
        folder = os.path.join(bus.root, "dl")
        os.mkdir(folder)
        s, w = bus.watcher(["download.done"])
        s.settimeout(10)
        proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "downloads.py"), "--dir", bus.dir,
                                 "--folder", folder], stdout=subprocess.DEVNULL, env=bus.env)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        time.sleep(0.5)
        for name, told in ((b"k\xe4ynti.pdf", "k?ynti.pdf"), (b"next.pdf", "next.pdf")):
            path = os.path.join(os.fsencode(folder), name)
            with open(path + b".part", "wb") as f:
                f.write(b"%PDF-1.4 hello")
            os.rename(path + b".part", path)
            got = json.loads(w.readline())["data"]
            self.assertEqual((got["name"], got["path"]), (told, os.path.join(folder, told)))
        self.assertIsNone(proc.poll())


if __name__ == "__main__":
    unittest.main()
