#!/usr/bin/env python3
"""The watch over a print, against the fake OctoPrint: its signals, history and picture, through a stop, a pause, a sleep, a printer switched off and a server out of reach (#4470): `.github/ci/check.py --test plugins/forge/lib/watch_test.py`."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../config/signals")]
import catalog  # noqa: E402
import fake_octoprint as fake  # noqa: E402
import library  # noqa: E402
import octoprint  # noqa: E402
import printer  # noqa: E402
import shapes  # noqa: E402
import tell  # noqa: E402
import testbus  # noqa: E402
import watch  # noqa: E402
from printer import PrinterError  # noqa: E402

PICTURE = b"\xff\xd8 the bed"
COMMAND = os.path.join(os.path.dirname(HERE), "bin", "nightforge")


class Told:
    """tell.py's place: what was told, in its order."""

    def __init__(self):
        self.events, self.states, self.messages, self.nobody = [], [], [], False

    def signal(self, topic, data):
        self.events.append((topic.removeprefix("forge.print."), data))

    def state(self, data):
        self.states.append((data["state"], data["busy"]))

    def away(self):
        return self.nobody

    def inbox(self, data, picture):
        self.messages.append((data["name"], picture))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["FORGE_LIBRARY"] = os.path.join(self.tmp.name, "Prints")
        self.addCleanup(os.environ.pop, "FORGE_LIBRARY")
        fake.JOB_SECONDS = 600
        srv = fake.serve(0, shapes.KEY, PICTURE)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url, self.machine = "http://127.0.0.1:%d" % srv.server_address[1], fake.Handler.printer
        self.op = octoprint.OctoPrint(self.url, shapes.KEY)
        with library.new("Pipe hook") as p:
            p.data.update(material="pla", copies=2, picture="none.png")
        self.p = p
        with open(p.path("plate.gcode"), "w", encoding="ascii") as f:
            f.write("G28\n")

    def begin(self):
        self.op.start(self.p.path("plate.gcode"), self.p.id + ".gcode")
        self.p.started({"material": "pla", "copies": 2, "grams": 12.5})


class Watch(Base):
    def setUp(self):
        super().setUp()
        self.slept, self.reached = 0, True          # seconds gone by for the watch, and whether the server answers
        self.awake = 0
        self.told = Told()

    def look(self):
        if not self.reached:
            raise PrinterError("no answer")
        return octoprint.OctoPrint.look(self.op)

    def watch(self):
        self.op.look = self.look
        return watch.Watch(self.p, self.p.history()[-1], lambda: self.op, self.told, lambda: time.time() + self.slept,
                           lambda: self.awake)

    def names(self):
        return [n for n, _ in self.told.events]

    def result(self):
        last = self.p.history()[-1]
        return last["result"], last["seconds"]

    def test_a_locked_keyring_is_left_alone(self):
        self.begin()
        w = watch.Watch(self.p, self.p.history()[-1], tell=self.told)
        with mock.patch.object(printer, "address", return_value=self.url), \
                mock.patch.object(printer, "secret", return_value=shapes.KEY) as secret, \
                mock.patch.object(printer, "keyring_early", return_value=True) as early:
            self.assertFalse(w.step())
            secret.assert_not_called()              # it would open gnome-keyring's prompt (#4590)
            early.return_value = False              # the password at the login screen
            self.assertFalse(w.step())
            secret.assert_called_once()
        self.assertEqual(self.names(), ["started"])

    def test_from_start_to_end(self):
        self.begin()
        w = self.watch()
        self.assertFalse(w.step())
        self.assertFalse(w.step())
        self.op.pause()
        self.assertFalse(w.step())
        self.op.resume()
        self.assertFalse(w.step())
        self.machine.started -= 700
        self.assertTrue(w.step())
        self.assertEqual(self.names(), ["started", "paused", "started", "done"])
        self.assertEqual([d["resumed"] for n, d in self.told.events if n == "started"], [False, True])
        self.assertEqual(self.told.states, [("printing", True), ("paused", True), ("printing", True), ("idle", False)])
        self.assertEqual(self.result(), ("done", 600))
        done = self.told.events[-1][1]
        self.assertEqual((done["id"], done["copies"], done["took"], done["grams"]), ("pipe-hook", 2, "10 min", 12.5))
        with open(done["picture"], "rb") as f:
            self.assertEqual((done["picture"], f.read()), (self.p.path("thumb.jpg"), PICTURE))
        # The print's own, for the history (#5441): thumb.jpg becomes the next one's
        with open(self.p.path("photos", "%d.jpg" % w.at), "rb") as f:
            self.assertEqual(f.read(), PICTURE)
        self.assertEqual(self.told.messages, [])

    def test_away_gets_a_message(self):
        self.begin()
        w, self.told.nobody = self.watch(), True
        w.step()
        self.machine.started -= 700
        w.step()
        self.assertEqual(self.told.messages, [("Pipe hook", self.p.path("thumb.jpg"))])

    def photo(self, w):
        with open(self.p.path("thumb.jpg"), "rb") as f, open(self.p.path("photos", "%d.jpg" % w.at), "rb") as g:
            return f.read(), g.read()

    def test_the_picture_is_of_the_print_before_it_is_lifted_off(self):
        """#5558: the sheet came off with the print as the printer stopped, and the still OctoPrint's end brought was of
        an empty bed. The last still of the print's end stretch is its picture, with no Done pressed in the window."""
        self.begin()
        w = self.watch()
        self.assertFalse(w.step())
        cameras = mock.patch.object(octoprint.OctoPrint, "camera", autospec=True, side_effect=lambda op: fake.Handler.snapshot)
        with cameras as camera:
            self.assertFalse(w.step())
            camera.assert_not_called()                  # nine minutes left: no still yet
            self.machine.started -= 600 - watch.NEAR_END_SECONDS + 10
            self.assertFalse(w.step())
            self.assertFalse(w.step())                  # within STILL_EVERY of the first: no second one
            self.assertEqual(camera.call_count, 1)
            fake.Handler.snapshot = b"\xff\xd8 the print on the bed"
            self.slept += watch.STILL_EVERY
            self.assertFalse(w.step())
            self.assertEqual(camera.call_count, 2)
            fake.Handler.snapshot = b"\xff\xd8 an empty bed"
            self.machine.started -= 200
            self.assertTrue(w.step())                   # finished: the watch sees it done
        self.assertEqual(self.names()[-1], "done")
        self.assertEqual(self.photo(w), (b"\xff\xd8 the print on the bed",) * 2)

    def test_a_still_from_before_a_sleep_is_not_kept(self):
        """The computer slept through the end: a still of its last stretch is long gone by, and the end's isn't fresh."""
        self.begin()
        w = self.watch()
        w.step()
        self.machine.started -= 600 - 30
        w.step()
        self.assertIsNotNone(w.still)
        self.slept += watch.FRESH_PICTURE + 60
        self.machine.started -= 700
        self.assertTrue(w.step())
        self.assertFalse(os.path.exists(self.p.path("thumb.jpg")))

    def test_without_a_camera(self):
        fake.Handler.snapshot = None
        self.begin()
        w = self.watch()
        w.step()
        self.machine.started -= 700
        self.assertTrue(w.step())
        self.assertEqual((self.names()[-1], self.told.events[-1][1]["picture"]), ("done", None))
        self.assertFalse(os.path.exists(self.p.path("thumb.jpg")))

    def test_stopped_here_and_at_the_printer(self):
        for here in (True, False):
            self.told = Told()
            self.begin()
            w = self.watch()
            w.step()
            self.op.stop()
            if here:
                self.p.ended("stopped", 42)
            self.assertTrue(w.step())
            self.assertEqual((self.names(), self.told.events[-1][1]["reason"]), (["started", "failed"], "stopped"))
            self.assertEqual(self.told.states[-1], ("idle", False))
            self.assertEqual(self.result()[0], "stopped")
            self.p.change_history(lambda h: h.clear() or True)

    def test_a_stop_is_over_once_the_printer_is(self):
        self.begin()
        w = self.watch()
        w.step()
        self.p.ended("stopped", 42)
        self.assertFalse(w.step())                  # OctoPrint says Cancelling until the head is parked
        self.op.stop()
        self.assertTrue(w.step())
        self.assertEqual(self.told.states[-1], ("idle", False))

    def test_the_printer_goes_off(self):
        self.begin()
        w = self.watch()
        w.step()
        self.machine.breaks("Error: Thermal runaway")
        self.assertTrue(w.step())
        name, data = self.told.events[-1]
        self.assertEqual((name, data["reason"], data["message"]), ("failed", "printer", "Error: Thermal runaway"))
        self.assertEqual((self.result()[0], self.p.history()[-1]["why"]), ("failed", "Error: Thermal runaway"))
        self.assertEqual(self.told.states[-1], ("error", False))

    def test_done_while_asleep_and_switched_off_since(self):
        self.begin()
        w = self.watch()
        w.step()
        self.machine.started -= 700
        self.machine.job()                          # it ended, and only then the printer went off
        self.machine.breaks("Offline")
        self.slept = 7200
        self.assertTrue(w.step())
        self.assertEqual((self.names()[-1], self.result()), ("done", ("done", 600)))
        self.assertIsNone(self.told.events[-1][1]["picture"])       # the bed may be empty by now

    def test_a_server_out_of_reach(self):
        self.begin()
        w = self.watch()
        w.step()
        self.reached, self.slept = False, 50000     # a long sleep alone loses nothing
        self.assertFalse(w.step())
        self.assertEqual(self.told.states, [("printing", True)])
        self.awake = 40
        self.assertFalse(w.step())
        self.assertEqual((self.told.states[-1], self.names()), (("offline", False), ["started"]))
        self.awake = 4000
        self.assertFalse(w.step())
        self.assertFalse(w.step())
        self.assertEqual((self.names(), self.told.events[-1][1]["reason"]), (["started", "failed"], "lost"))
        self.assertEqual((self.result()[0], w.pause), (None, watch.POLL_LOST))
        self.reached = True
        self.assertFalse(w.step())                  # it was printing all the time
        self.assertEqual((self.names()[-1], self.told.events[-1][1]["resumed"]), ("started", True))
        self.machine.started -= 700
        self.assertTrue(w.step())
        self.assertEqual((self.names()[-1], self.told.states[-1]), ("done", ("idle", False)))

    def test_not_begun_yet(self):
        self.p.started({"copies": 1})
        w = self.watch()
        self.assertFalse(w.step())
        self.slept = 61
        self.assertTrue(w.step())
        self.assertEqual(self.result()[0], "stopped")

    def test_a_watch_begun_in_the_middle(self):
        self.begin()
        self.slept = 300
        w = self.watch()
        w.step()
        self.assertEqual((self.names(), self.told.states), ([], [("printing", True)]))

    def test_anothers_print_leaves_nothing_on(self):
        self.begin()
        w = self.watch()
        w.step()
        self.op.stop()
        self.op.start(self.p.path("plate.gcode"), "other.gcode")
        self.assertTrue(w.step())
        self.assertEqual(self.told.states[-1], ("unknown", False))

    def test_the_service_stopped(self):
        self.begin()

        def sleep(seconds):
            raise SystemExit
        with self.assertRaises(SystemExit):
            watch.follow(self.watch(), sleep)
        self.assertEqual((self.told.states[-1], self.result()[0]), (("unknown", False), None))


class Inbox(unittest.TestCase):
    def test_a_message_with_the_picture(self):
        """Inbox takes no hidden file, and the model's picture is one."""
        with tempfile.TemporaryDirectory(dir="/tmp") as home:
            os.mkdir(os.path.join(home, ".cache"))
            picture = os.path.join(home, ".cache", "hook.png")
            with open(picture, "wb") as f:
                f.write(b"\x89PNG")
            with mock.patch.dict(os.environ, {"HOME": home, "XDG_RUNTIME_DIR": home}):
                tell.inbox({"id": "pipe-hook", "name": "Pipe hook", "copies": 4, "material": "pla", "seconds": 7440}, picture)
                got, = json.loads(subprocess.run([tell.NIGHTDRIVE, "inbox", "list", "--json"], capture_output=True,
                                                 text=True, check=True).stdout)["messages"]
                whole = subprocess.run([tell.NIGHTDRIVE, "inbox", "show", got["id"], "--json"], capture_output=True, text=True,
                                       check=True).stdout
            self.assertEqual(got["title"], "Pipe hook × 4 is ready")
            self.assertIn("2 h 4 min", whole)
            self.assertIn("pipe-hook.png", whole)


class OnTheBus(Base):
    """`nightforge watch` itself, its signals on a bus of the test's own."""

    def test_signals(self):
        fake.JOB_SECONDS = 600
        self.begin()
        bus = testbus.Bus().start()
        self.addCleanup(bus.stop)
        env = {**bus.env, "FORGE_LIBRARY": library.root(), "FORGE_OCTOPRINT_URL": self.url, "FORGE_OCTOPRINT_KEY": shapes.KEY}
        s, f = bus.watcher(["forge.*"])
        with s, f:
            s.settimeout(20)
            proc = subprocess.Popen([COMMAND, "watch"], env=env, stdin=subprocess.DEVNULL)
            self.addCleanup(proc.wait)
            self.addCleanup(proc.kill)
            got = [json.loads(f.readline()) for _ in range(2)]
            self.assertEqual(subprocess.run([COMMAND, "watch"], env=env, timeout=20).returncode, 0)   # leaves it to the first
            self.machine.started -= 700
            got += [json.loads(f.readline()) for _ in range(2)]
            self.assertEqual(proc.wait(20), 0)
        self.assertEqual([m["t"] for m in got],
                         ["forge.printer.state", "forge.print.started", "forge.printer.state", "forge.print.done"])
        self.assertEqual((got[2]["kind"], got[2]["data"]["busy"]), ("state", False))
        entries = {e["name"]: e for e in catalog.load()[0]}
        for m in got:           # told_by and told_to only when the printer's computer told the end (#4981)
            self.assertEqual(set(m["data"]), set(entries[m["t"]]["data"]) - {"told_by", "told_to"}, m["t"])

    def test_the_catalogue_is_sound(self):
        self.assertEqual(catalog.check_file(os.path.join(HERE, "../signals.json")), [])


if __name__ == "__main__":
    unittest.main()
