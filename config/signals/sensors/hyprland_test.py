#!/usr/bin/env python3
"""Hyprland's socket2 to the bus, end to end (sensors/hyprland.py, Dashboard #3766): a socket2 of the test's own
writes lines, the sensor reads them and a broker of the test's own (testbus.py) passes them on, with their keys
and kinds. A held-back title comes by itself, without another line to wake the sensor."""
import json, os, shutil, socket, sys, tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.dont_write_bytecode = True
import hypr_windows, hyprland, testbus  # noqa: E402


class FollowTest(unittest.TestCase):
    def setUp(self):
        self.bus = testbus.Bus().start()
        self.hypr = tempfile.mkdtemp(prefix="hy", dir="/tmp")
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(os.path.join(self.hypr, ".socket2.sock"))
        self.server.listen(1)

    def tearDown(self):
        self.server.close()
        shutil.rmtree(self.hypr, ignore_errors=True)
        self.bus.stop()

    def read_until(self, f, last):
        out = []
        while not out or not last(out[-1]):
            out.append(json.loads(f.readline()))
        return out

    def test_lines_become_signals(self):
        s, f = self.bus.watcher(["app.*", "window.*"])
        w = hypr_windows.Windows(hyprland.Sender(self.bus.dir), lambda c: c.title(), lambda c, t: False)
        # No hyprctl answers for this socket: the sensor starts from no windows
        snap = hyprland.snapshot
        hyprland.snapshot = lambda sdir: ([], "", "1", "DP-1")
        self.addCleanup(setattr, hyprland, "snapshot", snap)
        t = threading.Thread(target=hyprland.follow, args=(self.hypr, [w]), daemon=True)
        t.start()
        conn, _ = self.server.accept()
        with conn:
            conn.sendall(b"openwindow>>b1,2,zoom,Meeting\nactivewindowv2>>b1\n")
            conn.sendall(b"windowtitlev2>>b1,Mee")       # half a line: the rest comes in the next read
            conn.sendall(b"ting 2\nwindowtitlev2>>b1,Meeting 3\n")
            got = self.read_until(f, lambda m: m["t"] == "window.focused" and m["data"].get("title") == "Meeting 3")
            conn.sendall(b"closewindow>>b1\n")
            got += self.read_until(f, lambda m: m["t"] == "window.focused" and m["data"] == {})
        t.join(2)
        s.close()
        self.assertFalse(t.is_alive(), "follow returns when the socket closes")
        # window.focused is a coalesced state (the broker may merge two close together): its order, not its count
        self.assertEqual([(m["t"], m.get("key"), m["kind"]) for m in got if m["t"] != "window.focused"], [
            ("window.opened", None, "event"), ("app.opened", "zoom", "event"),
            ("window.closed", None, "event"), ("app.closed", "zoom", "event")])
        titles = [m["data"].get("title") for m in got if m["t"] == "window.focused"]
        self.assertEqual(titles[-2:], ["Meeting 3", None])
        self.assertTrue(all(m["src"] == "hyprland" for m in got))


class SocketDirTest(unittest.TestCase):
    def test_finds_the_instance_or_the_newest(self):
        root = tempfile.mkdtemp(prefix="hy", dir="/tmp")
        self.addCleanup(shutil.rmtree, root, True)
        for name, age in (("old", 100), ("new", 0)):
            d = os.path.join(root, "hypr", name)
            os.makedirs(d)
            open(os.path.join(d, ".socket2.sock"), "w").close()
            os.utime(d, (time.time() - age,) * 2)
        env = {"XDG_RUNTIME_DIR": root, "HYPRLAND_INSTANCE_SIGNATURE": "old"}
        old = {k: os.environ.get(k) for k in env}
        try:
            os.environ.update(env)
            self.assertEqual(os.path.basename(hyprland.socket_dir()), "old")
            os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = "gone"
            self.assertEqual(os.path.basename(hyprland.socket_dir()), "new")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
