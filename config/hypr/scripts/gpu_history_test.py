#!/usr/bin/env python3
"""The log of the GPU's turns and its timeouts (#5983): made-up holders, a made-up kernel's log and GPU files. Nothing
here touches a GPU or the machine's own log, as NIGHTDRIVE_GPU_TEST names a folder of the test's own."""
import contextlib
import io
import json
import os
import signal
import stat
import subprocess
import sys
import time
import unittest
import warnings
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gpu_history  # noqa: E402
import gpu_timeout  # noqa: E402
import gpu_turn  # noqa: E402
import gpu_who  # noqa: E402
from gpu_turn_test import SCRIPT, Case  # noqa: E402

LINE = "asahi 406400000.gpu: ** GPU timeout nya~!!!!! **"
# The kernel's own words of 25.12.2026, two of its thirteen
KERNEL = LINE + """
asahi 406400000.gpu:   Event slot: 6
asahi 406400000.gpu:   Fault info: FaultInfo {
    address: 0x2ffbdf4440,
    sideband: 0x16,
    vm_slot: 0x12,
    unit_code: 0xaa,
    unit: dVDM_ILD,
    read: true,
    reason: Unmapped,
}
asahi 406400000.gpu:   Halt count: 1
""" + LINE + """
asahi 406400000.gpu:   Fault info: FaultInfo {
    address: 0x11fffbd800,
    vm_slot: 0x12,
    unit: UL1C(
        0x1,
    ),
    read: true,
    reason: Unmapped,
}
"""


class Log(Case):
    def turns(self):
        return list(gpu_history.turns(gpu_history.read()).values())

    def shown(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gpu_turn.main(["log", *args]), 0)
        return out.getvalue()

    def ended(self, n=1):
        self.until(lambda: sum("ended" in t for t in self.turns()) >= n)
        return self.turns()


class Ends(Log):
    def test_by_itself(self):
        p = self.start(sys.executable, "-I", SCRIPT, "run", "--light", "--", "sh", "-c", "exit 3",
                       env={**os.environ, "NIGHTDRIVE_TASK": "5983"}, cwd=self.dir)
        self.assertEqual(p.wait(10), 3)
        t, = self.turns()
        self.assertEqual((t["kind"], t["who"]["what"], t["who"]["task"], t["who"]["folder"], t["how"]),
                         ("light", "sh -c exit 3", 5983, self.dir.name, {"code": 3}))
        self.assertLessEqual(t["asked"], t["started"])
        self.assertIn(f"sh -c exit 3 (pid {p.pid}, #5983, {self.dir.name})\n    exit code 3", self.shown())

    def test_by_a_signal_and_from_whom(self):
        p, _ = self.holder()
        killer = self.start("sh", "-c", f"kill -TERM {p.pid}; exec sleep 60", cwd=self.dir)
        self.assertEqual(p.wait(10), 143)
        how = self.turns()[0]["how"]
        self.assertEqual((how["signal"], how["asked"]["signal"], how["asked"]["by"]["pid"]), ("SIGTERM", "SIGTERM", killer.pid))
        self.assertIn("ended by SIGTERM, asked to with SIGTERM by ", self.shown())

    def test_a_sender_gone_by_then(self):
        with mock.patch.object(gpu_who, "about", lambda pid: {"pid": pid, "what": "?"}):
            self.assertEqual(gpu_turn.signal_from.sender(77), {"pid": 77, "what": "a program gone by now"})
        self.assertEqual(gpu_turn.signal_from.sender(0)["what"], "the kernel")

    def test_the_program_alone_killed(self):
        p, child = self.holder()
        os.kill(child, signal.SIGKILL)
        self.assertEqual(p.wait(10), 137)
        self.assertEqual(self.turns()[0]["how"], {"signal": "SIGKILL"})
        self.assertIn("by whom isn't known", self.shown())

    def test_a_killed_holder_gets_its_end_from_the_next(self):
        p, _ = self.holder()
        self.assertIn("has it now", self.shown())
        p.kill()
        p.wait()
        self.assertIn("no end: its program was killed or crashed\n", self.shown())
        gpu_turn.take("heavy").release()
        first, second = self.turns()
        self.assertEqual((first["how"], second["how"]), ({"lost": "killed"}, {"why": ""}))
        self.assertIn("crashed, noticed at", self.shown())

    def test_a_waiting_one_never_reads_as_a_holder(self):
        self.holder()
        for sig, code in ((signal.SIGTERM, 143), (signal.SIGKILL, -9)):
            p, _ = self.run_(name="waits")
            self.until(lambda: gpu_turn.everyone()[1] == [p.pid])
            p.send_signal(sig)
            self.assertEqual(p.wait(10), code)
        gpu_history.sweep()
        said = self.shown()
        self.assertEqual(said.count("  no turn  "), 2)
        self.assertIn("got none: ended while it waited (143)", said)
        self.assertIn("never had it: it went while it waited", said)

    def test_the_mac_went_down(self):
        with mock.patch.object(gpu_history, "boot", lambda: "the boot before"):
            gpu_turn.take("heavy").held.clear()
        gpu_history.sweep()
        self.assertEqual(self.turns()[0]["how"], {"lost": "boot"})
        self.assertIn("the Mac went down", self.shown())

    def test_a_turn_that_never_came(self):
        self.holder()
        self.refused("light")
        self.assertIn("refused", self.turns()[1]["how"])
        self.assertIn("got none: no turn on the GPU", self.shown())

    def test_one_inside_another(self):
        with gpu_turn.take("heavy"):
            with self.assertRaises(SystemExit), gpu_turn.take("light"):
                raise SystemExit(4)
        outer, inner = self.turns()
        self.assertEqual((inner["inside"], inner["how"], outer["how"]), (True, {"code": 4}, {"why": ""}))

    def test_a_test_windows_keeper_tells_it(self):
        def keeper(*cmd):
            with gpu_turn.take("light") as t:
                p = self.start(sys.executable, "-I", os.path.join(HERE, "testwin_proc.py"), *cmd, pass_fds=t.fds(),
                               env=t.hand({**os.environ, "NIGHTDRIVE_TESTWIN": "TESTWIN-7"}))
                t.handed(p.pid)
            return p
        mark = self.dir / "env"
        p = keeper("sh", "-c", f"env > {mark}.new; mv {mark}.new {mark}; exec sleep 60")
        self.until(mark.exists)
        self.assertNotIn(gpu_history.HANDED, mark.read_text())
        self.assertIn("has it now", self.shown())       # though the testwin that took it has given up its part
        p.terminate()
        self.assertEqual(p.wait(10), 143)
        how = self.turns()[0]["how"]
        self.assertEqual((how["signal"], how["asked"]["by"]["pid"]), ("SIGTERM", os.getpid()))
        p = keeper("sh", "-c", f"trap '' TERM; touch {mark}.2; while :; do sleep 0.1; done")
        self.until((self.dir / "env.2").exists)
        p.terminate()
        p.wait(10)
        self.assertIn("hadn't ended 1.5 s after", self.turns()[1]["how"]["killed"])
        self.assertEqual(keeper("sh", "-c", "exit 0").wait(10), 0)
        self.assertEqual(self.turns()[2]["how"], {"code": 0})


class File(Log):
    def test_small_and_for_the_user_alone(self):
        with mock.patch.object(gpu_history, "KEPT", 2000):
            for _ in range(20):
                gpu_turn.take("light").release()
        names = sorted(p.name for p in self.dir.glob("gpu-turns*"))
        self.assertEqual(names, ["gpu-turns.jsonl", "gpu-turns.jsonl.1"])
        for n in names:
            self.assertLess((self.dir / n).stat().st_size, 3500)
            self.assertEqual(stat.S_IMODE((self.dir / n).stat().st_mode), 0o600)
        self.assertTrue(self.turns())

    def test_a_log_that_cant_be_written_stops_nothing(self):
        (self.dir / "gpu-turns.jsonl").mkdir()
        err = io.StringIO()
        with contextlib.redirect_stderr(err), gpu_turn.take("heavy") as t:
            self.assertTrue(t.held)
        self.assertIn("isn't written", err.getvalue())

    def test_a_line_cut_short(self):
        gpu_turn.take("heavy").release()
        with open(gpu_history.file(), "a") as f:
            f.write('{"t": 1, "eve')
        self.assertEqual(len(self.turns()), 1)
        gpu_turn.take("heavy").release()        # the next line isn't lost with it
        self.assertEqual([t["how"] for t in self.turns()], [{"why": ""}] * 2)

    def test_nobody_reads_why_it_isnt_written(self):
        (self.dir / "gpu-turns.jsonl").mkdir()
        with mock.patch.object(gpu_history.sys, "stderr", mock.Mock(write=mock.Mock(side_effect=BrokenPipeError))):
            gpu_history.write("asked", "x")

    def test_who_has_it_now_is_always_there(self):
        holder, _ = self.holder("--light")
        for _ in range(3):
            gpu_turn.take("light").release()
        said = self.shown("2")
        self.assertIn(f"(pid {holder.pid}, ", said)
        self.assertEqual((said.count("has it now"), said.count("given back")), (1, 2))

    def test_how_many(self):
        self.assertIn("No turns", self.shown())
        for _ in range(3):
            gpu_turn.take("light").release()
        self.assertEqual(self.shown("2").count("given back"), 2)
        self.assertEqual(len(json.loads(self.shown("1", "--json"))["turns"]), 1)


class Timeout(Log):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(gpu_timeout.gpu_log, "since", lambda at: ["printf", "%s", KERNEL])
        p.start()
        self.addCleanup(p.stop)
        self.users = ({42: ["9"]}, [43], 1)

    def record(self, watch, at):
        real = gpu_who.about
        about = lambda pid: {"pid": 42, "what": "Hyprland https://a.example/b"} if pid == 42 else {"pid": 43, "what": "cat -u"} if pid == 43 else real(pid)  # noqa: E731
        with mock.patch.object(gpu_who, "gpu_users", lambda: self.users), mock.patch.object(gpu_who, "about", about), \
                mock.patch.object(gpu_timeout, "FAULT_AFTER", 0):
            watch.line(LINE, at)

    def test_it_names_the_holder_the_waiting_and_the_rest(self):
        before, _ = self.holder(name="before")
        before.terminate()
        before.wait(10)
        holder, _ = self.holder(name="now")
        waiter, _ = self.run_("--light", name="later")
        self.until(lambda: gpu_turn.everyone()[1] == [waiter.pid])
        at = time.time()
        watch = gpu_timeout.Watch()
        self.record(watch, at)
        self.record(watch, at + 0.5)        # the same burst
        self.record(gpu_timeout.Watch(), at)     # the service started again
        self.until(lambda: any(r["event"] == "fault" for r in gpu_history.read()))
        said = self.shown()
        self.assertEqual(said.count("THE GPU TIMED OUT, 2 times"), 1, said)
        block = said[said.index("THE GPU"):]
        for text in (f"had the turn (heavy): sh -c echo $$ > {self.dir}/started-now".replace(os.path.expanduser("~"), "~")[:60],
                     f"(pid {holder.pid}, ", "waited: sh -c", f"(pid {waiter.pid}, ", "s before: sh -c",
                     f"(pid {before.pid}, ", "had the GPU open: Hyprland https://… (pid 42)", "with an open file of theirs: cat 43",
                     "Unmapped read in vm_slot 0x12 by dVDM_ILD at 0x2ffbdf4440", "by UL1C at 0x11fffbd800"):
            self.assertIn(text, block)
        r, = json.loads(self.shown("--json"))["timeouts"]
        self.assertEqual(([h["pid"] for h in r["had"]], [w["pid"] for w in r["waiting"]]), ([holder.pid], [waiter.pid]))
        # A new one later has a record of its own
        self.record(watch, at + 0.5 + gpu_timeout.BURST)
        self.assertEqual(len(json.loads(self.shown("--json"))["timeouts"]), 2)

    def test_one_killed_long_ago_isnt_said_to_have_ended_just_then(self):
        p, _ = self.holder()
        p.kill()
        p.wait()
        self.record(gpu_timeout.Watch(), time.time())
        block = self.shown().partition("THE GPU")[2]
        self.assertIn("was killed or crashed at some time from ", block)
        self.assertNotIn("after: ", block)
        self.assertNotIn("before: ", block)

    def test_from_the_kernels_log_itself(self):
        # As journalctl gives it, through the thread's own reading
        entry = json.dumps({"MESSAGE": LINE + "\n", "__REALTIME_TIMESTAMP": str(int(time.time() * 1e6))})
        self.set(journal="not json\n" + entry + "\n")
        with mock.patch.object(gpu_timeout.gpu_log, "FOLLOW_FAILED", ["cat", str(self.dir / "journal")]), \
                mock.patch.object(gpu_timeout.time, "sleep", mock.Mock(side_effect=KeyboardInterrupt)), \
                warnings.catch_warnings(action="ignore"), \
                contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(KeyboardInterrupt):
            gpu_timeout.Watch().run()
        self.assertIn("JSONDecodeError", out.getvalue())
        self.assertEqual([r["line"] for r in gpu_history.read() if r["event"] == "timeout"], [LINE])


# From Aurora's public issues (aurora-silicon/linux), an M5's and its other driver's
AURORA = (
    "drm_aurora 582600000.gpu: watchdog gave up on a render command of asid 44 (QID 79): at the head 2006 ms, allowance 2000 ms",
    "aurora 2300000000.gpu: G17: watchdog gave up on a render command of owner 70: allowance 2000 ms, at the head of its queue",
    "aurora: asahi: G17: compute publication of owner 209 gave up after 30001 ms; ms by wait: sources=0 channel=30001",
    # Put together from drm_aurora.ko's strings: never seen in a log
    "drm_aurora 2302600000.gpu: Aurora GPU firmware crashed; aborting in-flight fences",
    "drm_aurora 2302600000.gpu: GPU recovery failed (ETIMEDOUT); GPU unusable until reboot",
    "drm_aurora 2302600000.gpu: Tier 3 recovery phase 3 timeout (phase=2)",
    "drm_aurora 2302600000.gpu: GPU recovery timed out waiting for phase 3 (phase=2)",
)
LOST = "drm_aurora 582600000.gpu: GPU work of a client failed (ETIMEDOUT, asid 44, 9 commands in flight); the client sees a lost device"


class Aurora(unittest.TestCase):
    def test_its_lines(self):
        log = gpu_timeout.gpu_log
        for line in AURORA:
            self.assertRegex(line, log.TIMED_OUT)
            self.assertRegex(line, log.FAILED)
        self.assertRegex(LOST, log.FAILED)
        self.assertNotRegex(LOST, log.TIMED_OUT)
        for line in ("drm_aurora 582600000.gpu: watchdog renewed a render command of asid 40 (QID 31): behind another VM's",
                     "aurora: G17 capacity refusal LowerVa count=512 at g17/object.rs:97",
                     # What each start of it says
                     "drm_aurora 2302600000.gpu: Aurora GPU probe [5/5]: Apple G17C (M5 Max) ready (tier=3, hal=300, asids=5..=62)",
                     "usb 1-1: watchdog gave up on a thing"):
            self.assertNotRegex(line, log.FAILED)

    def test_asahi_s_are_as_they_were(self):
        log = gpu_timeout.gpu_log
        job = "asahi 406400000.gpu: QueueJob 1: Job timed out on the DRM scheduler, things will probably break"
        self.assertRegex(job, log.TIMED_OUT)
        self.assertRegex(LINE, log.FAILED)
        self.assertNotRegex(LINE, log.TIMED_OUT)
        self.assertEqual(gpu_timeout.faults(KERNEL)[0], 2)

    def test_faults(self):
        n, said = gpu_timeout.faults("\n".join([*AURORA[:2], LOST]))
        self.assertEqual((n, said), (2, ["gave up on a command of asid 44", "gave up on a command of owner 70"]))


class Users(unittest.TestCase):
    def test_an_open_file_passed_on_is_its_openers(self):
        files = {"10": {"1"}, "11": {"1"}, "12": {"1", "2"}, "13": set(), "14": {""}}

        def gpu_files(pid):
            if pid == "15":
                raise PermissionError
            return files[pid]
        with mock.patch.object(gpu_who.os, "listdir", lambda _: [*files, "15", "self"]), \
                mock.patch.object(gpu_who, "gpu_files", gpu_files), mock.patch.object(gpu_who, "began", lambda p: p), \
                mock.patch.object(gpu_who.os, "stat", lambda _: mock.Mock(st_uid=os.getuid())):
            self.assertEqual(gpu_who.gpu_users(), ({10: ["1"], 12: ["2"], 14: [""]}, [11], 1))

    def test_no_gpu_file(self):
        self.assertEqual(gpu_who.gpu_files(os.getpid()), set())


if __name__ == "__main__":
    unittest.main()
