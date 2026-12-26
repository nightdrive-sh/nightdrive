"""nightdrive bench's numbers kept and compared, its events read, its items (#5925). No window is opened."""
import importlib.machinery
import importlib.util
import os
import socket
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import bench_store as store  # noqa: E402
from bench_events import Events  # noqa: E402

loader = importlib.machinery.SourceFileLoader("bench", os.path.join(HERE, "bench"))
bench = importlib.util.module_from_spec(importlib.util.spec_from_loader("bench", loader))
loader.exec_module(bench)


def run(desk=(), **items):
    return {"desk": list(desk), "results": {i: {"warm": store.summary(t)} for i, t in items.items()}}


class Store(unittest.TestCase):
    def test_kept_and_compared_with_the_newest_that_has_it(self):
        with tempfile.TemporaryDirectory() as d:
            file = os.path.join(d, "nightdrive/bench.json")
            self.assertEqual(store.load(file), [])
            for r in (run(mail=[500], notes=[300, 310, 320]), run(mail=[400])):
                store.save(file, r)
            rows = {r["item"]: r for r in store.rows(run(mail=[600], notes=[200], text=[1]), store.load(file))}
        self.assertEqual((rows["mail"]["before"], rows["mail"]["change"], rows["mail"]["noise"]), (400, 200, False))
        self.assertEqual((rows["notes"]["before"], rows["notes"]["change"]), (310, -110))
        self.assertNotIn("change", rows["text"])

    def test_a_broken_file_is_not_written_over(self):
        with tempfile.TemporaryDirectory() as d:
            file = os.path.join(d, "bench.json")
            with open(file, "w") as f:
                f.write("{")
            with self.assertRaises(ValueError):
                store.load(file)

    def test_the_desk_is_not_compared_with_the_sandbox(self):
        past = [run(launcher=[100]), run(desk=["launcher"], launcher=[150], mail=[9])]
        rows = {r["item"]: r for r in store.rows(run(launcher=[110], mail=[10]), past)}
        self.assertEqual((rows["launcher"]["before"], rows["mail"]["before"]), (100, 9))

    def test_noise_and_order(self):
        rows = store.rows(run(a=[99, 100, 130], b=[900]), [run(a=[90, 95, 101], b=[500])])
        self.assertEqual([(r["item"], r["noise"]) for r in rows], [("b", False), ("a", True)])
        self.assertIn("+400 ms (+80%)", store.table(rows))
        self.assertIn("within the spread", store.table(rows))


class Items(unittest.TestCase):
    def test_chosen(self):
        apps = {"mail": "", "notes": ""}
        self.assertEqual(bench.chosen(["notes", "launcher", "notes"], apps), (["notes"], ["launcher"]))
        self.assertEqual(bench.chosen(["apps"], apps), (["mail", "notes"], []))
        self.assertEqual(bench.chosen([], apps), (["mail", "notes"], list(bench.bench_desktop.ITEMS)))
        with self.assertRaises(SystemExit):
            bench.chosen(["nosuch"], apps)

    def test_settings_is_an_app_beside_the_plugins(self):
        apps = bench.bench_apps.apps(os.path.join(HERE, "../../.."))
        self.assertTrue({"settings", "notes", "tasks"} <= set(apps))
        for folder in apps.values():
            self.assertTrue(os.path.isfile(os.path.join(folder, "shell.qml")), folder)

    def test_a_result_is_the_last_line_or_a_reason(self):
        self.assertEqual(bench.bench_desktop.result(["printf", 'talk\n{"shell": {}}\n'], 1), {"shell": {}})
        with self.assertRaisesRegex(bench.bench_desktop.Failed, "no luck"):
            bench.bench_desktop.result(["sh", "-c", "echo no luck >&2; exit 3"], 1)

    def test_a_sandbox_that_didnt_start_says_all_of_it(self):
        """The logs' ends are in what `up` says, and the container they were in is gone (#6054)."""
        said = "== KWin\n" + "a line\n" * 9 + "it didn't start\n"
        up, down = types.SimpleNamespace(returncode=2, stdout=said, stderr=""), types.SimpleNamespace(returncode=0)
        desktop = bench.bench_desktop
        with mock.patch.object(desktop.subprocess, "run", side_effect=[up, down]), \
                mock.patch.object(desktop.gpu_turn, "take"), mock.patch.object(desktop.shutil, "rmtree"), \
                self.assertRaises(desktop.Failed) as e:
            desktop.in_sandbox("/nowhere", ["shell"], 1, 1)
        self.assertEqual(str(e.exception), "no sandbox:\n" + said.strip())


class Interrupted(unittest.TestCase):
    def test_what_was_measured_is_kept_when_the_desktop_goes(self):
        args = types.SimpleNamespace(cold=1, rounds=1, desk=False)
        gone = bench.bench_session.NoDesktop("locked")
        late = bench.subprocess.TimeoutExpired("hyprctl", 10)
        for end, why in ((None, "locked"), (late, "Hyprland stopped answering")):       # its close may fail too
            desk = mock.MagicMock()
            desk.__enter__.return_value.app.return_value = {"warm": [5]}
            desk.__exit__.side_effect = [end] if end else None
            desk.__exit__.return_value = False
            with mock.patch.object(bench.bench_apps, "Bench", return_value=desk), mock.patch.object(bench, "say"), \
                    mock.patch.object(bench.bench_session, "check", side_effect=[None, gone]):
                times, failed = bench.measure(HERE + "/../../..", ["mail", "notes", "tasks"], [], args)
            self.assertEqual((times, failed), ({"mail": {"warm": [5]}}, {"notes": why, "tasks": why}))
        self.assertEqual(bench.reasons(failed), ["notes, tasks: Hyprland stopped answering"])


class Shell(unittest.TestCase):
    def test_a_sandbox_s_shell_is_not_the_desk_s(self):
        import bench_inside as inside
        said = types.SimpleNamespace(stdout="11\n22\n")
        with mock.patch.object(inside.subprocess, "run", return_value=said), \
                mock.patch.object(inside.os, "readlink", lambda p: "pid:[2]" if "/11/" in p else "pid:[1]"):
            self.assertEqual(inside.shell_pid(), 22)


class Hyprland(unittest.TestCase):
    def test_events(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "s")
            server = socket.socket(socket.AF_UNIX)
            self.addCleanup(server.close)
            server.bind(path)
            server.listen(1)
            with Events(path) as ev:
                conn = server.accept()[0]
                since = time.time_ns()
                conn.sendall(b"openlayer>>other\nopenwindow>>ab,1,cl")       # a line may come in two reads
                conn.sendall(b"ass,Title, with a comma\n")
                came = ev.wait("openwindow", lambda s: s.split(",")[0] == "ab", since, 5)
                self.assertGreaterEqual(came, since)
                self.assertIsNone(ev.wait("openlayer", lambda s: s == "nightdrive-bar", since, 0.05))
                self.assertIsNone(ev.wait("openlayer", lambda s: s == "other", time.time_ns(), 0.05))
                conn.close()


if __name__ == "__main__":
    unittest.main()
