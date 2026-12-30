#!/usr/bin/env python3
"""The turns on the GPU (#5967), with made-up holders (sleeping processes), load and kernel log: nothing here touches a
GPU or the machine's own locks, as NIGHTDRIVE_GPU_TEST names a folder of the test's own."""
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gpu_software  # noqa: E402
import gpu_turn  # noqa: E402

SCRIPT = os.path.join(HERE, "gpu_turn.py")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.set(load="1", cores="12")
        for p in (mock.patch.dict(os.environ, {gpu_turn.TEST: str(self.dir)}), mock.patch.object(gpu_turn, "TICK", 0.3),
                  mock.patch.object(gpu_turn, "say", self.said().append)):
            p.start()
            self.addCleanup(p.stop)

    def said(self):
        self.lines = []
        return self.lines

    def set(self, **files):
        for name, text in files.items():
            (self.dir / name.replace("_", ".")).write_text(text)

    def start(self, *argv, **kw):
        """A process in a session of its own, ended with the test."""
        p = subprocess.Popen(argv, start_new_session=True, stderr=subprocess.PIPE, text=True, **kw)

        def end():
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            p.stderr.close()
        self.addCleanup(end)
        return p

    def run_(self, *args, name="x"):
        """`gpu run ARGS`, whose command notes its start in the file `name` and sleeps."""
        mark = self.dir / f"started-{name}"
        return self.start(sys.executable, "-I", SCRIPT, "run", *args, "--", "sh", "-c", f"echo $$ > {mark}; exec sleep 60"), mark

    def until(self, test, seconds=15):
        end = time.monotonic() + seconds
        while not test():
            self.assertLess(time.monotonic(), end, "didn't happen")
            time.sleep(0.03)

    def holder(self, *args, name="x"):
        p, mark = self.run_(*args, name=name)
        self.until(lambda: mark.exists() and mark.read_text())
        return p, int(mark.read_text())

    def refused(self, kind, wait=0.4):
        with mock.patch.object(gpu_turn, "WAIT", wait), self.assertRaises(gpu_turn.NoTurn) as e:
            gpu_turn.take(kind)
        return str(e.exception)


class Queue(Case):
    def test_a_heavy_one_is_alone(self):
        self.holder()
        for kind in ("heavy", "light"):
            self.assertIn("sleep 60", self.refused(kind))
        self.assertIn("Waiting for the GPU (heavy): it is used by sh -c", self.lines[0])
        self.assertEqual(len([line for line in self.lines if "(heavy)" in line]), 1)       # said once, not at each look

    def test_two_light_ones_share_and_keep_a_heavy_one_out(self):
        self.holder("--light", name="a")
        self.refused("heavy")
        with gpu_turn.take("light") as t:
            self.assertFalse(t.waited)
        self.holder("--light", name="b")
        self.refused("light")
        self.refused("heavy")

    def test_a_dead_holder_gives_it_back(self):
        p, child = self.holder()
        os.kill(p.pid, signal.SIGKILL)
        with gpu_turn.take("heavy") as t:
            self.assertEqual(t.kind, "heavy")

        def ended():
            try:
                return gpu_turn.parent(child) == 0 or b"sleep" not in Path(f"/proc/{child}/cmdline").read_bytes()
            except (FileNotFoundError, ProcessLookupError):     # gone, maybe between the look and the read
                return True
        self.until(ended)       # its command went with it

    def test_the_first_in_the_queue_isnt_passed(self):
        # A light one would fit beside the light holder, but a heavy one waits before it
        first, _ = self.holder("--light", name="a")
        heavy, started = self.run_(name="heavy")
        self.until(lambda: gpu_turn.everyone()[1] == [heavy.pid])
        light, later = self.run_("--light", name="b")
        self.until(lambda: sorted(gpu_turn.everyone()[1]) == sorted([heavy.pid, light.pid]))
        time.sleep(0.3)
        self.assertFalse(started.exists() or later.exists())
        first.terminate()
        self.until(started.exists)
        self.assertFalse(later.exists())
        heavy.terminate()
        self.until(later.exists)

    def test_signals_and_exit_codes_pass(self):
        p, _ = self.holder()
        p.terminate()
        self.assertEqual(p.wait(10), 143)
        p = self.start(sys.executable, "-I", SCRIPT, "run", "--", "sh", "-c", f"exit $(( ${gpu_turn.IN_TURN}0 + 7 ))",
                       env={**os.environ, gpu_turn.IN_TURN: "3"})
        self.assertEqual(p.wait(10), 7)     # heavy0, an unset name, is 0: what it was given was replaced


class OldName(Case):
    def flock(self, *cmd):
        return self.start("flock", str(self.dir / "old.lock"), *cmd)

    def test_who_took_the_old_lock_by_hand_is_waited_for(self):
        p = self.flock("sleep", "50")
        self.until(lambda: gpu_turn.everyone()[0] == [(p.pid, "heavy")])
        self.assertIn("sleep 50", self.refused("light"))
        self.refused("heavy")

    def test_a_turn_holds_the_old_lock(self):
        for kind in ("heavy", "light"):
            with gpu_turn.take(kind):
                self.assertEqual(self.start("flock", "-n", str(self.dir / "old.lock"), "true").wait(10), 1)
            self.assertEqual(self.start("flock", "-n", str(self.dir / "old.lock"), "true").wait(10), 0)

    def test_light_ones_dont_pass_who_waits_for_it(self):
        first, _ = self.holder("--light", name="a")
        waiter = self.flock("sh", "-c", f"touch {self.dir}/got; sleep 60")
        self.until(lambda: gpu_turn.locks(waiter.pid, {gpu_turn.path("old")}) == {gpu_turn.path("old"): ""})
        _, later = self.run_("--light", name="b")
        time.sleep(1)
        self.assertFalse(later.exists())
        first.terminate()
        self.until((self.dir / "got").exists)
        self.assertFalse(later.exists())
        os.killpg(waiter.pid, signal.SIGKILL)
        self.until(later.exists)

    def test_a_tool_run_under_it_doesnt_wait_for_itself(self):
        p = self.flock("sh", "-c", f"{sys.executable} -I {SCRIPT} run -- true; exit $?")
        self.assertEqual(p.wait(10), 0)

    def test_a_kept_light_window_leaves_the_old_lock(self):
        with gpu_turn.take("light") as t:
            keeper = self.start("sleep", "60", pass_fds=t.fds())
        self.assertEqual(self.start("flock", "-n", str(self.dir / "old.lock"), "true").wait(10), 0)
        self.refused("heavy")
        with gpu_turn.take("light"):
            self.refused_in_child("--light")
        keeper.kill()
        keeper.wait()
        with gpu_turn.take("heavy") as t:
            self.assertEqual(len(t.fds()), 2)

    def refused_in_child(self, *args):
        """From a process beside this one, as one under this has its turn."""
        p = self.start("setsid", "-f", "sh", "-c", f"{sys.executable} -I {SCRIPT} run {' '.join(args)} -- touch {self.dir}/in")
        p.wait(10)
        self.until(lambda: gpu_turn.everyone()[1])
        self.assertFalse((self.dir / "in").exists())


class Nested(Case):
    def test_inside_a_turn(self):
        with gpu_turn.take("light"):
            with gpu_turn.take("light") as t:
                self.assertEqual(t.held, {})
            with self.assertRaisesRegex(gpu_turn.NoTurn, "inside a light turn"):
                gpu_turn.take("heavy")
        with gpu_turn.take("heavy"), gpu_turn.take("light") as t:
            self.assertEqual(t.held, {})


class Refusals(Case):
    def test_after_a_failed_gpu(self):
        self.set(kernel_log="usb 1-1: new device\n")
        gpu_turn.take("heavy").release()
        for line in ("asahi 406400000.gpu: ** GPU timeout nya~!!!!! **",
                     "asahi 406400000.gpu: QueueJob 2: Job timed out on the DRM scheduler, things will break",
                     "drm_aurora 2302600000.gpu: watchdog gave up on a render command of asid 44 (QID 79): at the head 2006 ms",
                     "drm_aurora 2302600000.gpu: GPU work of a client failed (ETIMEDOUT, asid 44, 9 commands in flight)"):
            self.set(kernel_log=line + "\nlater\n")
            with self.assertRaisesRegex(gpu_turn.NoTurn, "restart the Mac first.*" + line.split()[0]):
                gpu_turn.take("light")
            p = self.start(sys.executable, "-I", SCRIPT, "run", "--", "touch", str(self.dir / "ran"))
            self.assertEqual(p.wait(10), gpu_turn.NO_TURN)
            self.assertFalse((self.dir / "ran").exists())

    def test_failed_while_waiting(self):
        first, _ = self.holder(name="a")
        second, started = self.run_(name="b")
        self.until(lambda: gpu_turn.everyone()[1] == [second.pid])
        self.set(kernel_log="asahi 1.gpu: ** GPU timeout **")
        first.terminate()
        self.assertEqual(second.wait(10), gpu_turn.NO_TURN)
        self.assertFalse(started.exists())

    def test_load(self):
        gpu_turn.wait_load()
        self.assertEqual(self.lines, [])
        with mock.patch.object(gpu_turn, "WAIT", 0.1), self.assertRaises(gpu_turn.NoTurn):
            gpu_turn.wait_load()        # one right after it, before its load shows
        (self.dir / "load-start").unlink()
        self.set(load="80")
        with mock.patch.object(gpu_turn, "WAIT", 0.1), self.assertRaisesRegex(gpu_turn.NoTurn, "over 12"):
            gpu_turn.wait_load()
        with mock.patch.object(gpu_turn.time, "sleep", lambda _: self.set(load="11")):
            self.assertTrue(gpu_turn.wait_load())
        self.assertIn("Waiting for the load to come under 12: it is 80", self.lines)
        # The next one waits for this one's load to show in the average
        with mock.patch.object(gpu_turn, "WAIT", 0.1), self.assertRaises(gpu_turn.NoTurn):
            gpu_turn.wait_load()

    def test_the_load_is_looked_at_again_once_the_turn_has_come(self):
        first, _ = self.holder(name="a")
        second, started = self.run_("--load", name="b")
        self.until(lambda: gpu_turn.everyone()[1] == [second.pid])
        self.set(load="90")
        first.terminate()
        self.until(lambda: gpu_turn.everyone() == ([], []))     # it gave the turn back
        time.sleep(0.5)
        self.assertFalse(started.exists())
        self.set(load="2")
        os.utime(self.dir / "load-start", (1, 1))
        self.until(started.exists)

    def test_a_failed_gpu_is_said_before_the_load(self):
        self.set(kernel_log="asahi 1.gpu: ** GPU timeout **", load="80")
        with self.assertRaisesRegex(gpu_turn.NoTurn, "restart the Mac"):
            gpu_turn.wait_load()

    def test_only_on_an_apple_silicon_macs_own_session(self):
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.dir)}):
            del os.environ[gpu_turn.TEST]
            self.assertFalse(gpu_turn.applies())
            self.assertEqual(gpu_turn.take("heavy").held, {})
            gpu_turn.wait_load()


class Queues(Case):
    """An M5's GPU has 32 queues in all, and the desktop keeps 6 (gpu_queues.py, #6360)."""

    def test_a_turn_leaves_the_desktop_its_own(self):
        for kind in ("light", "heavy"):
            most = 24
            self.set(queues=f"{most} a=7 b=7")
            with gpu_turn.take(kind) as t:
                self.assertFalse(t.waited)
            self.set(queues=f"{most + 1} a=7 b=7")
            self.assertIn(f"{most + 1} of the GPU's 32 queues are taken (14 by sandboxes), this needs 2", self.refused(kind))
        self.assertIn("Waiting for the GPU", self.lines[0])

    def test_what_a_sandbox_opens_later_is_kept(self):
        self.set(queues="23 a=5")
        self.assertIn("2 more are kept for the sandboxes' own apps", self.refused("light"))

    def test_work_in_a_sandbox_that_is_up_needs_none(self):
        self.set(queues="26 a=7")
        self.refused("light")
        with gpu_turn.take("light", need=0) as t:
            self.assertFalse(t.waited)
        self.set(queues="30 a=5")       # its end may be what frees some
        with gpu_turn.take("light", need=0) as t:
            self.assertFalse(t.waited)

    def test_it_starts_once_some_are_free(self):
        self.set(queues="30 a=15")
        p, started = self.run_()
        self.until(lambda: gpu_turn.everyone() == ([], [p.pid]))
        time.sleep(0.5)
        self.assertFalse(started.exists())
        self.set(queues="20 a=7")
        self.until(started.exists)

    def test_those_taken_while_it_waited_for_its_turn_count(self):
        first, _ = self.holder(name="a")
        second, started = self.run_(name="b")
        self.until(lambda: gpu_turn.everyone()[1] == [second.pid])
        self.set(queues="30 a=15")
        first.terminate()
        self.until(lambda: gpu_turn.everyone() == ([], [second.pid]))
        # Not held while it waits: Cold Start's own flock gets through
        self.until(lambda: self.start("flock", "-n", str(self.dir / "old.lock"), "true").wait(10) == 0)
        self.assertFalse(started.exists())
        self.set(queues="20 a=7")
        self.until(started.exists)

    def test_one_that_waits_for_them_keeps_no_work_in_a_sandbox_out(self):
        """That work's end is what lets the sandbox go, whose queues the other waits for (#6368)"""
        self.set(queues="29 a=7")
        first, started = self.run_(name="a")
        self.until(lambda: gpu_turn.everyone() == ([], [first.pid]))
        second, later = self.run_("--light", name="b")
        self.until(lambda: gpu_turn.everyone() == ([], sorted([first.pid, second.pid])))
        _, child = self.holder("--light", "--in-sandbox", name="box")
        self.assertFalse(started.exists() or later.exists())
        self.set(queues="19")
        # In their order: the heavy one for the light one's end now, and the light one behind it
        self.until(lambda: gpu_turn.locks(first.pid, {gpu_turn.path("gate")}))
        time.sleep(0.5)
        self.assertFalse(started.exists() or later.exists())
        os.kill(child, signal.SIGKILL)
        self.until(started.exists)
        self.assertFalse(later.exists())
        first.terminate()
        self.until(later.exists)

    def test_with_enough_of_them_work_in_a_sandbox_keeps_its_place(self):
        holder, _ = self.holder(name="x")
        there, marks = [], []
        for name, args in (("a", ()), ("b", ()), ("box", ("--light", "--in-sandbox"))):
            p, mark = self.run_(*args, name=name)
            there.append(p)
            marks.append(mark)
            self.until(lambda: len(gpu_turn.everyone()[1]) == len(there))
        for p, mark, later in zip((holder, *there), marks, (marks[1:], marks[2:], ())):
            p.terminate()
            self.until(mark.exists)
            time.sleep(0.2)
            self.assertFalse(any(m.exists() for m in later))

    def test_inside_a_turn_nothing_waits(self):
        with gpu_turn.take("light"):
            self.set(queues="32 a=15")
            with gpu_turn.take("light") as t:
                self.assertEqual(t.held, {})


class Testwin(Case):
    def test_none_opens_after_a_failed_gpu(self):
        self.set(kernel_log="asahi 1.gpu: ** GPU timeout **")
        p = self.start(sys.executable, os.path.join(HERE, "testwin"), "--", "touch", str(self.dir / "ran"))
        self.assertEqual(p.wait(10), gpu_turn.NO_TURN)
        self.assertFalse((self.dir / "ran").exists())

    def test_the_keeper_holds_the_turn_and_its_program_doesnt(self):
        with gpu_turn.take("light") as t:
            keeper = self.start(sys.executable, "-I", os.path.join(HERE, "testwin_proc.py"), "sleep", "60",
                                pass_fds=t.fds(), env={**os.environ, "NIGHTDRIVE_TESTWIN": "TESTWIN-7"})
            wanted = {gpu_turn.path("turn")}
            child = lambda: [p for p in os.listdir("/proc") if p.isdigit() and gpu_turn.parent(p) == keeper.pid]    # noqa: E731
            self.until(child)
            self.assertEqual(gpu_turn.locks(keeper.pid, wanted), {gpu_turn.path("turn"): "light"})
            self.until(lambda: gpu_turn.locks(child()[0], wanted) == {})
        self.assertIn("TESTWIN-7: sleep 60", self.refused("heavy"))


class Weight(Case):
    def test_weight(self):
        for name, qml in (("maps", "import QtQuick\nimport QtWebEngine\n"), ("mail", "import QtQuick\n// no QtWebEngine\n")):
            (self.dir / name).mkdir()
            (self.dir / name / "shell.qml").write_text("import QtQuick\n")
            (self.dir / name / "View.qml").write_text(qml)
        for name in ("maps", "mail"):
            (self.dir / f"p-{name}" / "bin").mkdir(parents=True)
            (self.dir / f"p-{name}" / "bin" / name).write_text("")
            (self.dir / name).rename(self.dir / f"p-{name}" / "app")
            (self.dir / name).symlink_to(self.dir / f"p-{name}" / "app")
        d = str(self.dir)
        for cmd, kind in ((["qs", "-p", d + "/maps"], "heavy"), (["sh", "-c", f"qs -p {d}/maps/shell.qml"], "heavy"),
                          (["qs", "-p", d + "/mail"], "light"), (["kitty"], "light"), ([d + "/p-maps/bin/maps"], "heavy"), ([d + "/p-mail/bin/mail"], "light"),
                          (["flatpak", "run", "com.brave.Browser"], "heavy"), (["/usr/bin/godot", "--path", "."], "heavy"),
                          (["env", "A=1", "brave-origin", "--user-data-dir=/tmp/p"], "heavy"), (["sh", "-c", "echo 'x"], "light")):
            self.assertEqual(gpu_turn.weight(cmd), kind, cmd)
        # Which of them testwin draws without the GPU (#6370): our apps alone, and only where its queues run out
        for pool, cmd, fits in ((32, ["qs", "-p", d + "/mail"], True), (32, ["sh", "-c", f"qs -p {d}/mail/shell.qml"], True),
                                (32, [d + "/p-mail/bin/mail"], True), (0, ["qs", "-p", d + "/mail"], False),
                                (32, ["qs", "-p", d + "/maps"], False), (32, ["kitty"], False),
                                (32, ["sh", "-c", f"brave & qs -p {d}/mail"], False)):
            with mock.patch.object(gpu_software.gpu_queues, "pool", lambda: pool):
                self.assertEqual(gpu_software.fits(cmd), fits, (pool, cmd))


if __name__ == "__main__":
    unittest.main()
