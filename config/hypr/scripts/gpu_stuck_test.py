#!/usr/bin/env python3
"""A heavy turn's program that has stopped using the GPU (#6368): made-up programs (sleeping processes) and times on the
GPU, which a file of the test's gives in place of the driver."""
import os
import signal
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gpu_history  # noqa: E402
import gpu_stuck  # noqa: E402
import gpu_turn  # noqa: E402
import gpu_who  # noqa: E402
from gpu_turn_test import Case  # noqa: E402

AURORA = """pos:	0
drm-driver:	aurora-agx
drm-client-id:	2227
drm-engine-render:	524999 ns
drm-curfreq-render:	0 Hz
drm-engine-compute:	0 ns
drm-engine-tiling:	1 ns
drm-total-system:	102288 KiB
"""
# `gpu run` with short times, and each program's time on the GPU from the file times/PID
RUN = f"""
import os, sys
sys.path.insert(0, {HERE!r})
import gpu_stuck, gpu_turn
def used(pid):
    try:
        return {{str(pid): int(open(os.path.join(os.environ[gpu_turn.TEST], "times", str(pid))).read() or 0)}}
    except OSError:
        return {{}}
gpu_stuck.used, gpu_stuck.STUCK, gpu_stuck.LOOK, gpu_stuck.END = used, 1, 0.1, 1
sys.exit(gpu_turn.main(["run", *sys.argv[1:]]))
"""


class Times(unittest.TestCase):
    def test_of_a_client(self):
        self.assertEqual(gpu_stuck.engines(AURORA), ("2227", 525000))
        self.assertIsNone(gpu_stuck.engines("drm-driver:\tasahi\ndrm-client-id:\t7\n"))
        self.assertIsNone(gpu_stuck.engines("pos:\t0\nflags:\t02\n"))


class Stuck(Case):
    def setUp(self):
        super().setUp()
        (self.dir / "times").mkdir()

    def gpu_run(self, script, *args):
        """`gpu run` of a shell script, which has $D for the test's folder."""
        return self.start(sys.executable, "-I", "-c", RUN, *args, "--", "sh", "-c", script,
                          env={**os.environ, "D": str(self.dir)}, cwd=self.dir)

    def pid(self, name):
        f = self.dir / name
        self.until(lambda: f.exists() and f.read_text().strip())
        return int(f.read_text())

    def time(self, pid, ns):
        new = self.dir / "times" / "new"
        new.write_text(str(ns))
        new.rename(self.dir / "times" / str(pid))       # never seen half written

    def how(self):
        return next(iter(gpu_history.turns(gpu_history.read()).values())).get("how")

    def test_it_is_ended_with_all_it_started_and_the_next_has_the_turn(self):
        # A game that doesn't end when asked to, below a script
        p = self.gpu_run("sh -c 'trap \"\" TERM; echo $$ > $D/game; while :; do sleep 0.1; done'; true")
        game = self.pid("game")
        self.time(game, 5)
        _, started = self.run_(name="next")
        self.until(started.exists, 30)
        self.assertEqual(gpu_who.began(game), 0)
        self.assertEqual(p.wait(10), 143)
        self.assertIn("no time on the GPU in", self.how()["stuck"])
        self.assertIn("stopped as stuck: no time on the GPU in", gpu_history.ending(
            next(iter(gpu_history.turns(gpu_history.read()).values())), gpu_history.boot()))

    def test_who_waits_for_its_queues_waits_for_it_too(self):
        self.set(queues="24")
        p = self.gpu_run("echo $$ > $D/game; exec sleep 60")
        self.time(self.pid("game"), 5)
        self.set(queues="26")
        self.run_(name="next")
        self.assertEqual(p.wait(15), 143)

    def test_nobody_waits_or_it_hasnt_had_the_gpu(self):
        for opened in True, False:
            p = self.gpu_run("echo $$ > $D/game; exec sleep 60")
            game = self.pid("game")
            if opened:
                self.time(game, 5)
            else:
                self.run_(name="next")
                self.until(lambda: gpu_turn.everyone()[1])
            time.sleep(2.5)
            self.assertIsNone(p.poll(), opened)
            p.terminate()
            p.wait(10)
            (self.dir / "game").unlink()

    def test_one_that_draws_goes_on(self):
        p = self.gpu_run("echo $$ > $D/game; exec sleep 60")
        game = self.pid("game")
        self.run_(name="next")
        over, ns = time.monotonic() + 3, 1
        while time.monotonic() < over:
            self.time(game, ns := ns + 1)
            time.sleep(0.05)
        self.assertIsNone(p.poll())

    def test_a_light_one_isnt_judged(self):
        p = self.gpu_run("echo $$ > $D/game; exec sleep 60", "--light")
        self.time(self.pid("game"), 5)
        self.run_(name="next")
        self.until(lambda: gpu_turn.everyone()[1])
        time.sleep(2.5)
        self.assertIsNone(p.poll())


class Beside(Case):
    """hidden_shot.sh's game is started by Hyprland, in the script's folder."""

    def test_its_game_is_looked_at_but_not_ended(self):
        old = self.start("bash", "-c", "exec -a godot sleep 60", cwd=self.dir)
        self.until(lambda: gpu_stuck.runs(old.pid)[0] == "godot")
        time.sleep(0.05)        # the start is told in hundredths of a second
        script = self.start("sleep", "60", cwd=self.dir)
        game, other = (self.start("bash", "-c", "exec -a godot sleep 60", cwd=d) for d in (self.dir, "/"))
        self.until(lambda: all(gpu_stuck.runs(p.pid)[0] == "godot" for p in (game, other)))
        with mock.patch.multiple(gpu_stuck, STUCK=0.5, LOOK=0.05, END=0.3,
                                 used=lambda pid: {"1": 5} if pid == game.pid else {}):
            watch = gpu_stuck.Watch(script.pid, lambda: True, gpu_turn.HEAVY, {"11"}, self.lines.append)
            self.until(lambda: watch.beside() == [game.pid] or watch.why)
            self.assertEqual(script.wait(10), -signal.SIGTERM)
            self.assertIn("no time on the GPU", watch.over())
        self.assertIsNone(game.poll())
        self.assertIn("still running: godot", self.lines[-1])

    def test_a_gpu_file_from_hyprland_isnt_its_own(self):
        script = self.start("sleep", "60", cwd=self.dir)
        with mock.patch.multiple(gpu_stuck, STUCK=0.2, LOOK=0.05, used=lambda pid: {"11": 0}):
            watch = gpu_stuck.Watch(script.pid, lambda: True, gpu_turn.HEAVY, {"11"}, self.lines.append)
            time.sleep(1)
            self.assertIsNone(script.poll())
            self.assertEqual(watch.over(), "")


if __name__ == "__main__":
    unittest.main()
