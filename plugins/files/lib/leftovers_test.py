"""leftovers.py: thumbs.py stopped midway (Files opened another folder) leaves neither its children, what they started,
nor its temporary folders, and doesn't wait for the files still in its queue (#5787)."""
import os, shutil, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leftovers, thumbs

# An ffmpeg that never gets done, deaf to SIGTERM, with a child of its own: writes both pids beside the videos
SLOW = """#!/bin/sh
trap '' TERM
sleep 60 &
echo "$$ $!" > "$PIDS/$$.tmp" && mv "$PIDS/$$.tmp" "$PIDS/$$.pid"
wait
"""


def alive(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"   # a zombie has ended
    except OSError:
        return False


def until(true, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.02)
    return False


class Stopped(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        for d in ("bin", "pids", "tmp", "cache"):
            (self.dir / d).mkdir()
        ffmpeg = self.dir / "bin/ffmpeg"
        ffmpeg.write_text(SLOW)
        ffmpeg.chmod(0o755)
        self.videos = [self.dir / f"{i}.mp4" for i in range(thumbs.WORKERS * 3)]
        for v in self.videos:
            v.write_bytes(b"video")

    def pids(self):
        return [int(p) for f in (self.dir / "pids").glob("*.pid") for p in f.read_text().split()]

    def kill_left(self):
        for p in self.pids():
            if alive(p):
                os.kill(p, signal.SIGKILL)

    def test_children_and_folders_gone(self):
        env = dict(os.environ, PATH=f"{self.dir}/bin:{os.environ['PATH']}", PIDS=str(self.dir / "pids"),
                   TMPDIR=str(self.dir / "tmp"), XDG_CACHE_HOME=str(self.dir / "cache"))
        run = subprocess.Popen([sys.executable, thumbs.__file__, "large", *map(str, self.videos)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(self.kill_left)
        self.addCleanup(run.stderr.close)
        self.addCleanup(run.wait)
        self.addCleanup(run.kill)
        self.assertTrue(until(lambda: len(self.pids()) == 2 * thumbs.WORKERS), "the drawing never started")
        self.assertEqual(len(list((self.dir / "tmp").glob("*/*"))), thumbs.WORKERS)      # a drawing's each, in the run's
        run.send_signal(signal.SIGTERM)
        # Long before a drawing's own time limit; not 0, which Thumbs.qml takes as a run that went through
        self.assertEqual(run.wait(timeout=thumbs.TIMEOUT / 2), 128 + signal.SIGTERM)
        self.assertEqual(run.stderr.read(), b"")
        self.assertTrue(until(lambda: not any(map(alive, self.pids())), 2), "a child was left")
        self.assertEqual(len(self.pids()), 2 * thumbs.WORKERS, "the queue went on")
        self.assertEqual(list((self.dir / "tmp").iterdir()), [])
        # Drawn the next time: being stopped isn't a failure of the file's
        self.assertEqual([p for p in (self.dir / "cache").rglob("*") if p.is_file()], [])


class Run(unittest.TestCase):
    def test_as_subprocess_run(self):
        self.assertEqual(leftovers.run(["echo", "hi"], timeout=10).stdout, b"hi\n")
        self.assertEqual(leftovers.run(["false"], timeout=10).returncode, 1)
        with self.assertRaises(subprocess.CalledProcessError):
            leftovers.run(["false"], timeout=10, check=True)
        with self.assertRaises(subprocess.TimeoutExpired):
            leftovers.run(["sleep", "30"], timeout=0.05)
        self.assertEqual(leftovers._children, set())

    def test_no_stdin(self):
        """A terminal's would stop it: it is in a group in the background"""
        self.assertEqual(leftovers.run(["readlink", "/proc/self/fd/0"], timeout=10).stdout, b"/dev/null\n")

    def test_folder_removed(self):
        with leftovers.folder() as d:
            leftovers.write(Path(d, "y"), b"y")
            self.assertEqual([p.name for p in Path(d).iterdir()], ["y"])
            Path(d, "in-the-way").mkdir()
            with self.assertRaises(OSError):
                leftovers.write(Path(d, "in-the-way"), b"x")
            self.assertEqual(len(list(Path(d).iterdir())), 2, "a part was left")
        self.assertFalse(os.path.exists(d))
        self.assertEqual(leftovers._folders, set())

    def test_tmpdir_for_the_libraries_too(self):
        before = tempfile.gettempdir(), os.environ.get("TMPDIR")
        with leftovers.tmpdir() as d:
            out = leftovers.run(["sh", "-c", "echo $TMPDIR"], timeout=10).stdout
            self.assertEqual((out.decode().strip(), tempfile.gettempdir()), (d, d))
        self.assertEqual((tempfile.gettempdir(), os.environ.get("TMPDIR")), before)
        self.assertFalse(os.path.exists(d))


if __name__ == "__main__":
    unittest.main()
