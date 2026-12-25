"""graphics.py: graphics.stuck from the kernel's line and a Hyprland that doesn't answer (#5968), never from load alone.
The journal and hyprctl are made up (scripts in a throwaway PATH), so neither the desktop's nor its bus is reached."""
import itertools, os, re, socket, sys, tempfile, threading, time, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import graphics  # noqa: E402
import gpu_log  # noqa: E402

LINE = ("asahi 406400000.gpu: QueueJob 22617381: Job timed out on the DRM scheduler, things will probably break "
        "(ran: true)")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.told = os.path.join(self.dir, graphics.TOLD)
        self.sent, self.sinces, self.over, self.bus = [], [], 0, True
        self.stamps = itertools.count(1)

    def send(self, topic, data, kind):
        self.assertEqual((topic, kind), ("graphics.stuck", "state"))
        if self.bus and data["on"]:
            if data["since"] not in self.sinces:       # a repeat of the same hang is no new one
                self.sinces.append(data["since"])
                self.sent.append(data["line"])
        elif self.bus:
            self.over += 1
        return self.bus


class Looks(Base):
    """The rule itself, on a clock of its own"""

    def setUp(self):
        super().setUp()
        self.now, self.says = 1000.0, True
        self.g = self.new()

    def new(self):
        return graphics.Graphics(self.send, self.told, answers=lambda: self.says, clock=lambda: self.now,
                                 stamp=lambda: str(next(self.stamps)))

    def looks(self, *answers):
        for self.says in answers:
            pause = self.g.look()
            self.now += pause or 0
        return pause

    def test_three_misses_after_the_line_tell_once(self):
        self.g.timed_out(LINE + "\n")
        self.assertEqual(self.looks(False, False), graphics.MISS_PAUSE_S)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.looks(False), graphics.PAUSE_S)
        self.assertEqual(self.sent, [LINE])
        self.g.timed_out(LINE)                        # the kernel goes on saying it, for half an hour that night
        self.looks(*[False] * 40)
        self.assertEqual(len(self.sent), 1)

    def test_an_answer_between_starts_the_count_again(self):
        self.g.timed_out(LINE)
        self.looks(False, False, True, False, False, True)
        self.assertEqual(self.sent, [])

    def test_no_hyprland_is_not_a_stuck_one(self):
        self.g.timed_out(LINE)
        self.looks(False, False, *[None] * 5)
        self.assertEqual(self.sent, [])

    def test_watched_for_a_while_after_the_line(self):
        # Hyprland may stop only later; one that goes on answering is left alone in the end
        self.g.timed_out(LINE)
        self.looks(True, True, True, False, False, False)
        self.assertEqual(len(self.sent), 1)
        os.unlink(self.told)
        self.g = self.new()
        self.g.timed_out(LINE)
        self.assertIsNone(self.looks(*[True] * (graphics.WATCH_S // graphics.PAUSE_S + 1)))

    def test_the_next_hang_is_told_once_this_one_is_over(self):
        self.g.timed_out(LINE)
        self.looks(False, False, False, True, False, False, False)      # one let through: the same hang
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.over, 0)
        self.looks(*[True] * graphics.OVER)
        self.assertEqual(self.over, 1)
        self.g.timed_out(LINE)
        self.looks(False, False, False)
        self.assertEqual(len(self.sent), 2)

    def test_a_restart_of_the_service_does_not_tell_again(self):
        self.g.timed_out(LINE)
        self.looks(False, False, False)
        self.g = self.new()
        self.g.timed_out(LINE)
        self.looks(False, False, False, False)
        self.assertEqual(len(self.sent), 1)

    def test_a_bus_that_was_away_gets_it_later(self):
        self.bus = False
        self.g.timed_out(LINE)
        self.looks(False, False, False)
        self.assertEqual(self.sent, [])
        self.bus = True
        self.looks(False)
        self.assertEqual(len(self.sent), 1)

    def test_an_end_is_told_whatever_the_bus_did(self):
        # The real Sender keeps what the bus didn't take and gives it later, so an end must always follow
        self.bus = False
        self.g.timed_out(LINE)
        self.looks(False, False, False)
        self.looks(*[True] * graphics.OVER)
        self.assertEqual(self.over, 0)
        self.bus = True
        self.looks(True)
        self.assertEqual(self.over, 1)
        self.assertFalse(os.path.exists(self.told))
        self.g.timed_out(LINE)
        self.looks(False, False, False)
        self.assertEqual(self.sinces, ["2"])            # the next hang, with a since of its own


class Whole(Base):
    """A made-up journalctl and hyprctl, the waits cut short"""

    def setUp(self):
        super().setUp()
        self.journal, self.asked = os.path.join(self.dir, "journal"), os.path.join(self.dir, "asked")
        open(self.journal, "w").close()
        self.script("journalctl", f'exec tail -n +1 -f "{self.journal}"')
        self.hyprctl("exit 0")
        sig = os.path.join(self.dir, "hypr/test")
        os.makedirs(sig)
        with open(os.path.join(sig, "hyprland.lock"), "w") as f:
            f.write(f"{os.getpid()}\nwayland-9\n")
        s = socket.socket(socket.AF_UNIX)
        self.addCleanup(s.close)
        s.bind(os.path.join(sig, ".socket.sock"))
        self.env = {"PATH": f"{self.dir}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": self.dir,
                    "HYPRLAND_INSTANCE_SIGNATURE": "test"}
        for p in (mock.patch.dict(os.environ, self.env),
                  mock.patch.multiple(graphics, ANSWER_S=0.3, MISS_PAUSE_S=0.05, PAUSE_S=0.05)):
            p.start()
            self.addCleanup(p.stop)

    def script(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path + ".new", "w") as f:
            f.write(f"#!/bin/sh\n{text}\n")
        os.chmod(path + ".new", 0o755)
        os.replace(path + ".new", path)

    def hyprctl(self, does):
        self.script("hyprctl", f'echo "$@" >> "{self.asked}"\n{does}')

    def start(self):
        real, self.procs = graphics.subprocess.Popen, []

        def popen(*a, **kw):
            p = real(*a, **kw)
            if a and a[0][0] == "journalctl":
                self.procs.append(p)
            return p
        patch = mock.patch.object(graphics.subprocess, "Popen", popen)
        patch.start()
        self.addCleanup(patch.stop)
        # The threads end with the test's process; their journal here
        self.addCleanup(lambda: [(p.kill(), p.wait()) for p in self.procs])
        done = threading.Event()

        def sleep(s):
            if done.wait(s):
                raise SystemExit      # ends the thread, quietly
        lines = graphics.Lines(gpu_log.follow(600))
        lines.start()
        t = threading.Thread(target=graphics.follow, args=(graphics.Graphics(self.send, self.told), lines, sleep),
                             daemon=True)
        t.start()
        self.addCleanup(lambda: (done.set(), lines.came.set(), t.join(5)))

    def kernel(self, line):
        with open(self.journal, "a") as f:
            f.write(line + "\n")

    def until(self, what, s=10):
        end = time.monotonic() + s
        while not what() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(what())

    def test_the_line_and_a_hung_hyprctl_tell_once(self):
        self.hyprctl("exec sleep 30")
        self.start()
        self.kernel(LINE)
        self.until(lambda: self.sent)
        self.kernel(LINE)
        time.sleep(1)
        self.assertEqual(self.sent, [LINE])

    def test_load_alone_is_not_even_asked_about(self):
        self.hyprctl("exec sleep 30")
        self.start()
        time.sleep(1)
        self.assertFalse(os.path.exists(self.asked))
        self.assertEqual(self.sent, [])

    def test_answers(self):
        self.assertIs(graphics.hyprland_answers(), True)
        self.hyprctl("exit 1")            # hyprctl's own time limit
        self.assertIs(graphics.hyprland_answers(), False)
        self.hyprctl("exec sleep 30")
        self.assertIs(graphics.hyprland_answers(), False)
        os.unlink(os.path.join(self.dir, "hypr/test/hyprland.lock"))
        self.assertIsNone(graphics.hyprland_answers())


class KernelLine(unittest.TestCase):
    def test_only_the_scheduler_s(self):
        self.assertTrue(re.search(gpu_log.TIMED_OUT, LINE))
        self.assertFalse(re.search(gpu_log.TIMED_OUT, "asahi 406400000.gpu: ** GPU timeout nya~!!!!! **"))   # it recovers


if __name__ == "__main__":
    unittest.main()
