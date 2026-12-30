#!/usr/bin/env python3
"""`check.py --test config/sandbox/soak/soak_test.py`: the soak without its container (the run itself: `nightdrive
sandbox soak --once`). What ends it, that it gives the GPU back and keeps the container frozen meanwhile, that a broken
container is replaced and a removed one isn't, and that a report cut off anywhere still tells what broke."""
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "crash")]
import box  # noqa: E402
import cycles  # noqa: E402
import guard  # noqa: E402
import health  # noqa: E402
import inside  # noqa: E402
import report  # noqa: E402
import soak  # noqa: E402


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def report(self):
        r = report.Report(self.dir / "r", "x at abc")
        self.addCleanup(r.close)
        return r


class GuardTest(Folder):
    def supply(self, name, **files):
        d = self.dir / name
        d.mkdir(exist_ok=True)
        for k, v in files.items():
            (d / k).write_text(v + "\n")

    def test_battery(self):
        self.assertFalse(guard.on_battery(self.dir), "a computer without a battery")
        self.supply("mouse", type="Battery", scope="Device", status="Discharging")
        self.assertFalse(guard.on_battery(self.dir), "a mouse's battery isn't the computer's")
        self.supply("bat", type="Battery", status="Discharging")
        self.supply("ac", type="Mains", online="0")
        self.assertTrue(guard.on_battery(self.dir))
        self.supply("usb", type="USB", online="1")
        self.assertFalse(guard.on_battery(self.dir), "a charger is in, though it gives less than is used")

    def why(self, gpu="", battery=False, free=100e9, mb=9000, **kw):
        with mock.patch.object(guard, "gpu_failed", return_value=gpu), mock.patch.object(guard, "on_battery", return_value=battery), \
                mock.patch.object(guard.shutil, "disk_usage", return_value=mock.Mock(free=free)), \
                mock.patch.object(guard, "memory_mb", return_value=mb):
            return guard.why_not(self.dir, **kw)

    def test_each_reason(self):
        self.assertEqual(self.why(), "")
        self.assertIn("GPU", self.why(gpu="asahi: timed out"))
        self.assertIn("battery", self.why(battery=True))
        self.assertEqual(self.why(battery=True, battery_ok=True), "")
        self.assertIn("free", self.why(free=5e9))
        self.assertIn("memory", self.why(mb=500))

    def ends(self, whys, until=1e12):
        """Runs a guard on these looks (the last one repeats): (the reason it ended by, how many looks it took)."""
        looks = []

        def look(*_):
            looks.append(1)
            return whys[min(len(looks), len(whys)) - 1]
        before = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)}
        g = guard.Guard(self.dir, until)
        try:
            with mock.patch.object(guard, "why_not", look), mock.patch.object(guard, "LOOK_S", 0.02):
                with self.assertRaises(guard.Stopped) as e:
                    g.start()           # its first look may end it before this returns, on a slow machine
                    time.sleep(5)       # wherever the run is, it ends there
                return str(e.exception), len(looks)
        finally:
            g.over.set()
            for s, h in before.items():
                signal.signal(s, h)

    def test_ends_the_run(self):
        self.assertEqual(self.ends(["the GPU has failed: x"]), ("the GPU has failed: x", 1))
        self.assertEqual(self.ends([""], until=0)[0], "the time is up")
        why, looks = self.ends(["on battery power: a", "", "on battery power: a"])
        self.assertEqual((why, looks), ("on battery power: a", 4), "a plug out for one look doesn't end it")

    def test_a_number_that_changes_still_counts(self):
        """The disk fills on: each look says another number, and the second one has to end it all the same."""
        with mock.patch.object(guard, "gpu_failed", return_value=""), mock.patch.object(guard, "memory_mb", return_value=9000), \
                mock.patch.object(guard.shutil, "disk_usage", side_effect=[mock.Mock(free=f) for f in (9e9, 8e9, 7e9, 6e9, 5e9)]):
            whys = [guard.why_not(self.dir, True) for _ in range(4)]
        self.assertLessEqual(self.ends(whys)[1], 2)


class FakeBox:
    """A container that answers each cycle with `told`, or breaks at the asked ones."""
    ids = {"cafe": None}

    def __init__(self, breaks=(), there=True, no_start=()):
        self.breaks, self.is_there, self.did, self.n, self.no_start = set(breaks), there, [], 0, set(no_start)

    def up(self):
        self.did.append("up")
        if self.did.count("up") in self.no_start:
            raise box.Broken("three sandboxes are up")

    def down(self): self.did.append("down")
    def freeze(self): self.did.append("freeze")
    def thaw(self): self.did.append("thaw")
    def there(self): return self.is_there
    def removed(self): return not self.is_there

    def run(self, limit, **want):
        self.did.append(want["do"])
        if want["do"] == "prepare":
            return
        self.n += 1
        yield {"say": "found", "what": "bus", "text": "stays down", "log": ["line"]}
        yield {"say": "alive"}
        if self.n in self.breaks:
            raise box.Broken("no word")
        yield {"say": "done", "seconds": 1}


class FakeTurns:
    def __init__(self, did): self.did = did
    def take(self, load=True, need=None): self.did.append("take")
    def give(self): self.did.append("give")


class RunTest(Folder):
    def go(self, the_box, cycles_, crashes=lambda *_: [], check=lambda: None):
        self.rep = self.report()
        with mock.patch.object(soak, "AGAIN_S", 0):
            return soak.Run(the_box, self.rep, FakeTurns(the_box.did), check, crashes).go(cycles_)

    def test_the_gpu_is_given_back_frozen(self):
        b = FakeBox()
        self.go(b, [("sleep", 0, 5), ("restart", 0, 0)])
        cycle = ["take", "thaw", "sleep", "freeze", "give"]
        self.assertEqual(b.did[-10:], cycle + ["take", "thaw", "restart", "freeze", "give"])
        self.assertLess(b.did.index("take"), b.did.index("up"), "its start draws too")

    def test_a_broken_container_is_replaced(self):
        b = FakeBox(breaks=[1])
        self.assertEqual(self.go(b, [("sleep", 0, 5), ("restart", 0, 0)]), "every cycle is done")
        self.assertEqual(b.did.count("up"), 2)
        self.assertIn(("the container", "no word"), self.rep.found)

    def test_not_for_ever(self):
        b = FakeBox(breaks=range(1, 100))
        with self.assertRaises(guard.Stopped):
            self.go(b, soak.plan())
        self.assertEqual(b.did.count("up"), soak.NEW_BOXES + 1)

    def test_a_removed_one_isnt(self):
        """Neither one in a cycle nor one that was just starting, and it isn't a finding."""
        for kw in ({"breaks": [1]}, {"no_start": [1]}):
            b = FakeBox(**kw)
            up = b.up

            def removed_meanwhile():
                b.is_there = False
                up()
            with mock.patch.object(b, "up", removed_meanwhile), self.assertRaisesRegex(guard.Stopped, "removed"):
                self.go(b, soak.plan())
            self.assertEqual(b.did.count("up"), 1)
            self.assertNotIn("the container", [what for what, _ in self.rep.found])

    def test_whose_crash_it_is(self):
        """Of this run's containers, a broken one before too; not one of another's, nor what crashed as its own ended."""
        def dump(cid, at, comm):
            return json.dumps({"COREDUMP_CGROUP": f"/user.slice/libpod-{cid}.scope/x", "COREDUMP_TIMESTAMP": str(at * 1000000),
                               "COREDUMP_COMM": comm, "COREDUMP_SIGNAL_NAME": "SIGSEGV", "__REALTIME_TIMESTAMP": "9"})
        lines = [dump("old", 50, "Hyprland"), dump("old", 101, "easyeffects"), dump("new", 200, "qs"), dump("else", 50, "x")]
        with mock.patch.object(soak.subprocess, "run", return_value=mock.Mock(stdout="\n".join(lines))):
            got = [comm for _, comm, _, _ in soak.crashes(0, {"old": 100, "new": None})]
        self.assertEqual(got, ["Hyprland", "qs"])

    def test_a_stop_as_it_starts_ends_all_of_the_start(self):
        """What makes the container ends too, or it would come after everything is tidied up."""
        b = box.Box(self.dir, self.dir, None)
        sign = self.dir / "made"
        with mock.patch.object(b, "sandbox", lambda *_: ["sh", "-c", f"sh -c 'sleep 0.6; touch {sign}' & wait"]), \
                mock.patch.object(box.subprocess.Popen, "communicate", side_effect=guard.Stopped("asked to stop")), \
                self.assertRaises(guard.Stopped):
            b.up()
        time.sleep(0.9)
        self.assertFalse(sign.exists())

    def test_a_stop_in_a_cycle_gives_the_turn_back(self):
        b = FakeBox()
        with mock.patch.object(b, "freeze", side_effect=guard.Stopped("asked to stop")), self.assertRaises(guard.Stopped):
            self.go(b, soak.plan())
        self.assertEqual(b.did[-1], "give")

    def test_crashes_are_told(self):
        """Each look goes back over the last one, for a dump written late: the same one is told once."""
        self.go(FakeBox(), [("sleep", 0, 5), ("restart", 0, 0)], lambda *_: [("17", "qs", "SIGSEGV", ["#0 x"])])
        one = self.rep.found[("qs", "crashed (SIGSEGV)")]
        self.assertEqual((one["log"], one["times"]), (["#0 x"], 1))

    def test_a_first_start_that_fails_ends_it(self):
        b = FakeBox(no_start=[1])
        with self.assertRaisesRegex(guard.Stopped, "three sandboxes"):
            self.go(b, soak.plan(once=True))
        self.assertEqual(b.did.count("up"), 1)

    def test_a_later_one_is_tried_again(self):
        """... and takes no cycle with it."""
        b = FakeBox(breaks=[1], no_start=[2, 3])
        self.assertEqual(self.go(b, [("sleep", 0, 5), ("restart", 0, 0)]), soak.DONE)
        self.assertEqual((b.did.count("up"), b.did[-3]), (4, "restart"))

    def test_a_lost_stop_ends_it_at_the_next_word(self):
        """Its exception was swallowed on the way (a cleanup that failed), and no signal comes after the first."""
        b, asked = FakeBox(), []

        def check():
            asked.append(1)
            if len(asked) > 3:
                raise guard.Stopped("asked to stop")
        with self.assertRaises(guard.Stopped):
            self.go(b, soak.plan(), check=check)
        self.assertLessEqual(b.n, 2)

    def test_a_stop_in_a_sleep(self):
        """It goes straight out: no thaw and no mend first, whose own failure would take its place."""
        did = []
        b = box.Box(self.dir, self.dir, FakeTurns(did))
        (self.dir / "power").mkdir()

        def root(what):
            did.append(what)
            if what == "sleep":
                (self.dir / "power/asleep").touch()
            if what == "mend":
                raise RuntimeError("no default route")
        with mock.patch.object(b, "root", root), mock.patch.object(b, "freeze"), \
                mock.patch.object(b, "thaw", lambda: did.append("thaw")), \
                mock.patch.object(box.time, "sleep", side_effect=guard.Stopped("asked to stop")), self.assertRaises(guard.Stopped):
            b.do({"what": "sleep", "seconds": 5, "cut": True})
        self.assertEqual(did, ["cut", "sleep", "give"])

    def test_only_its_own_container(self):
        ran = []
        with mock.patch.object(box.subprocess, "run", side_effect=lambda *a, **k: ran.append(a)):
            with mock.patch.object(box, "mounted", return_value="/home/x/dotfiles-soak"):
                box.remove(self.dir)
            self.assertEqual(ran, [])
            # Through a link (~/.cache may be one) it is still its own
            (self.dir / "real").mkdir()
            (self.dir / "link").symlink_to("real")
            with mock.patch.object(box, "mounted", side_effect=[str((self.dir / "real").resolve()), ""]):
                box.remove(self.dir / "link")
            self.assertEqual(len(ran), 1)

    def test_removed_on_purpose(self):
        b = box.Box(self.dir, self.dir, None)
        with mock.patch.object(box, "podman", return_value=mock.Mock(returncode=0)):
            self.assertTrue(b.there())
            (self.dir / "down").touch()     # `sandbox down` has begun, its container still there
            self.assertFalse(b.there())
            with mock.patch.object(box, "remove"):
                b.down()
            self.assertTrue(b.there(), "its own down is nobody's wish to end it")

    def test_outcome(self):
        for found, why_whole, code in ((0, True, 0), (1, True, 1), (0, False, 2)):
            r = self.report()
            r.begin("sleep", 0, 0)
            if found:
                r.broke("a", "b")
            r.end_cycle()
            r.end("x", why_whole)
            self.assertEqual(soak.outcome(self.dir / "r"), code)
        r = self.report()
        r.end("the time is up", True)
        self.assertEqual(soak.outcome(self.dir / "r"), 2, "no cycle, so nothing was tested")

    def test_plan(self):
        once = list(soak.plan(once=True))
        self.assertEqual(sorted(k for k, _, _ in once), sorted(cycles.KINDS))
        gen = soak.plan()
        many = [next(gen) for _ in range(300)]
        for kind in cycles.KINDS:       # each variant comes, not only the first
            self.assertGreater(len({n % 12 for k, n, _ in many if k == kind}), 10, kind)
        self.assertLess(max(soak.LENGTHS["sleep"]), 90, "systemd-sleep's own limit for its hook")


class ReportTest(Folder):
    def test_whole_at_any_moment(self):
        r = self.report()
        r.begin("sleep", 0, 5)
        r.broke("the lock", "didn't open", ["a line"])
        r.log("p #", 3, "p 1")
        text = (self.dir / "r/report.md").read_text()
        self.assertIn("Running", text)
        self.assertIn("cycle 1: sleep, 5 s", text, "what it was doing when it was cut off")
        events = [json.loads(line) for line in (self.dir / "r/events.jsonl").read_text().splitlines()]
        self.assertEqual([e["event"] for e in events], ["start", "cycle", "found", "log"], "on the disk before the cycle's end")
        r.end_cycle()
        r.end("asked to stop")
        text = (self.dir / "r/report.md").read_text()
        for part in ("asked to stop", "**the lock**: didn't open", "a line", "3 ×, first in cycle 1: `p 1`", "**1 broke**"):
            self.assertIn(part, text)

    def test_the_same_finding_once(self):
        r = self.report()
        for kind in ("sleep", "network", "sleep"):
            r.begin(kind, 0, 0)
            r.broke("bus", "stays down")
            r.end_cycle()
        one = r.found[("bus", "stays down")]
        self.assertEqual((len(r.found), one["times"], one["cycles"], one["kinds"]), (1, 3, [1, 2, 3], ["sleep", "network"]))

    def test_growth(self):
        r = self.report()
        for i in range(10):
            r.begin("sleep", i, 0)
            r.size({"bus": [7, 50 + 10 * i, 20], "steady": [8, 100, 20 + 10 * i], "young": [i, 10 + 50 * i, 9],
                    "processes": [0, 100 + i, 0]})
        self.assertEqual(r.grew(), ["bus: memory 70 → 140 MB, cycles 3–10", "steady: open files 40 → 110, cycles 3–10"])


class HubTest(unittest.TestCase):
    def test_a_finding_reads_the_same_in_each_cycle(self):
        texts = set()
        for n in (2, 13):
            hub = inside.Hub()
            hub.joined = True
            hub.cycle(n)
            with mock.patch.object(inside.Hub, "there", staticmethod(lambda name: "Before" in name)):
                texts.add(hub.after())
            with mock.patch.object(inside.Hub, "there", staticmethod(lambda name: True)):
                self.assertEqual(hub.after(), "")
        self.assertEqual(len(texts), 1)
        self.assertTrue(texts.pop())


class OneshotTest(unittest.TestCase):
    def test_what_runs_here(self):
        """Skipped by its Condition, or failing from the start: said, not counted as tested."""
        us = [mock.Mock(short=n) for n in ("runs", "skipped", "fails")]
        for u in us:
            u.name = u.short
        with mock.patch.object(cycles, "oneshots", return_value=us), mock.patch.dict(cycles.usual_s, clear=True), \
                mock.patch.object(cycles, "run_oneshot", lambda u: ("exit-code" if u.short == "fails" else "success", 0.1)), \
                mock.patch.object(health, "log", lambda since, _, name: ["systemd[194]: a.service - A skipped, unmet condition check ConditionPathExists=/x"] if name == "skipped" else ["Finished"]):
            self.assertEqual(cycles.time_oneshots(None, lambda: None), ["skipped", "fails"])
            self.assertEqual(list(cycles.usual_s), us[:1])

    def test_a_kill_that_came_too_late_is_tried_sooner(self):
        u, results = mock.Mock(), iter(["success", "signal"])
        u.name = "a"
        with mock.patch.dict(cycles.usual_s, {u: 0}), mock.patch.object(cycles.units, "systemctl", return_value=mock.Mock(stdout="inactive")), \
                mock.patch.object(cycles, "result", lambda _: next(results)):
            self.assertTrue(cycles.kill_midway(u, 0.9))


class HealthTest(Folder):
    def look(self, pids, restarts=None, desk=None, shells=(1,), failed=()):
        one = health.Look.__new__(health.Look)
        one.us = [mock.Mock(short=n) for n in pids]
        for u, n in zip(one.us, pids):
            u.name = n
        one.pids, one.restarts = pids, restarts or dict.fromkeys(pids, 0)
        one.desk, one.shells, one.failed = desk or {"Hyprland": 5}, list(shells), set(failed)
        return one

    def test_compare(self):
        before = self.look({"a": 1, "b": 2, "c": 3})
        self.assertEqual(health.compare(before, self.look({"a": 1, "b": 2, "c": 3}), set()), [])
        now = self.look({"a": 1, "b": 9, "c": 0}, {"a": 0, "b": 1, "c": 0}, {"Hyprland": 6}, (1, 2), ["x.service"])
        got = dict(health.compare(before, now, set()))
        self.assertEqual(sorted(got), ["Hyprland", "Quickshell", "b", "c", "x.service"])
        self.assertNotIn("b", dict(health.compare(before, now, {"b"})), "the cycle itself restarted it")
        self.assertIn("c", dict(health.compare(before, now, {"c"})), "restarted by the cycle, but not up")

    def test_two_shells_count_once_they_last(self):
        def procs(*pids):
            return {p: health.session.Proc(p, 1, 9, "qs", "qs") for p in pids}

        def lasting(first, *later):
            clock = iter(range(100))
            with mock.patch.object(health.session, "processes", side_effect=[*later, *[later[-1]] * 50] if later else []), \
                    mock.patch.object(health.time, "sleep"), mock.patch.object(health.time, "monotonic", lambda: next(clock)):
                return health.lasting_shells(first)
        self.assertEqual(lasting(procs(10)), [10], "one is not waited for")
        self.assertEqual(lasting(procs()), [], "nor none")
        self.assertEqual(lasting(procs(10, 20), procs(10, 20), procs(20)), [20], "the old one was on its way out")
        self.assertEqual(lasting(procs(10, 20), procs(10, 20)), [10, 20], "both stay")

    def test_the_same_line_again(self):
        a, b = ("2026-12-26T19:05:%s+02:00 nightdrive python3[%s]: OSError: 0x%s at %s" % x
                for x in (("01", 12, "aff", 7), ("44", 9912, "b00", 12)))
        self.assertEqual(health.pattern(a), health.pattern(b))
        self.assertTrue(health.TROUBLE.search(a))
        self.assertFalse(health.TROUBLE.search("nightdrive companion[5]: listening on 8747"))

    def test_broken_files(self):
        (self.dir / "good.json").write_text("{}")
        (self.dir / "half.json").write_text('{"a": ')
        with mock.patch.object(health, "STATE", [self.dir]), mock.patch.object(health.time, "sleep"):
            self.assertEqual(health.broken_files(), [str(self.dir / "half.json")])


class OnlyInTheContainer(unittest.TestCase):
    """None of this may ever reach the computer itself: its sleep, its network, its services."""

    def test_root_refuses_here(self):
        for what in ("sleep", "cut", "mend", "hub"):
            r = subprocess.run(["/bin/bash", str(HERE / "root"), what], capture_output=True, text=True, env={"PATH": "/nonexistent"})
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("only inside", r.stderr)

    def test_inside_refuses_here(self):
        r = subprocess.run([sys.executable, "-I", str(HERE / "inside.py")], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={**os.environ, "HOME": "/home/nd"})
        self.assertIn("only inside", r.stderr)

    def test_the_power_folder_is_mounted_over(self):
        text = (HERE.parent / "sandbox").read_text()
        self.assertRegex(text, r'extra=\(-v "\$p":/sys/power ')
        self.assertTrue(re.search(r"nightdrive-soak", (HERE / "asleep").read_text()))


if __name__ == "__main__":
    unittest.main()
