#!/usr/bin/env python3
"""A print that begins later (#4584), against the fake OctoPrint: begun by the computer it was set on or by the printer's, cancelled, missed, and through a restart and a sleep of either; and which of them tells its end to the phone (ends.py, #4981): `.github/ci/check.py --test plugins/forge/lib/later_test.py`."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import awake  # noqa: E402
import ends  # noqa: E402
import fake_octoprint as fake  # noqa: E402
import later  # noqa: E402
import library  # noqa: E402
import octoprint  # noqa: E402
import shapes  # noqa: E402
import wait  # noqa: E402
import watch  # noqa: E402
from printer import PrinterError  # noqa: E402

HOURS = 3600


class Phone:
    """Companion's push from outside its server (pushwatch.Outside), as the printer's computer has it."""

    def __init__(self):
        self.got, self.why, self.reached, self.fails = [], "", ["iPhone-1"], None

    def why_not(self, topic, data):
        return self.why

    def push(self, topic, data, took_by):
        self.got.append((topic, data))
        if self.fails:
            raise self.fails
        took_by.extend(self.reached)
        return len(self.reached)


class Later(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fake.JOB_SECONDS = 2 * HOURS
        srv = fake.serve(0, shapes.KEY)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.machine = fake.Handler.printer
        url = "http://127.0.0.1:%d" % srv.server_address[1]
        env = mock.patch.dict(os.environ, {"FORGE_LIBRARY": os.path.join(tmp.name, "Prints"), "FORGE_OCTOPRINT_URL": url,
                                           "FORGE_OCTOPRINT_KEY": shapes.KEY})
        env.start()
        self.addCleanup(env.stop)
        self.op = octoprint.OctoPrint(url, shapes.KEY)
        with library.new("T-rex") as self.p:
            self.p.data.update(material="pla", copies=2, model="rex.stl", slice={"seconds": 2 * HOURS, "grams": 12.5})
        with open(self.p.path("plate.gcode"), "w", encoding="ascii") as f:
            f.write("G28\n")
        self.said = int(time.time())
        self.now = self.said                # the clock of both computers; the fake's own is the real one
        self.missed, self.holds, self.phone = [], {}, Phone()
        self.restart()

    def restart(self):
        """Both computers' services begin again."""
        tell = mock.Mock(missed=lambda data: self.missed.append(data["reason"]))
        self.laptop = wait.Wait(lambda: self.op, tell, lambda: self.now, lambda url: False, self.keep)
        self.pc = awake.Keeper(lambda: self.op, lambda url: True, self.keep, lambda: self.now, lambda: self.phone)

    def keep(self, what, name, why=None, minutes=None):
        self.holds.pop(name, None)
        if what == "hold":
            self.holds[name] = why
        return True

    def schedule(self, hours=8):
        return later.schedule(self.p, self.now + hours * HOURS, self.op, self.now)

    def names(self):
        return sorted(self.machine.files)

    def to_start(self, after=1):
        self.now = later.load()["start"] + after

    def test_the_computer_it_was_set_on_begins_it(self):
        record = self.schedule()
        self.assertEqual(record["start"], self.said + 6 * HOURS)
        self.assertEqual(self.machine.state, "Operational")
        self.assertEqual(self.laptop.step(), wait.MINE)
        self.assertRegex(self.holds["forge-wait"], "^Forge waits to print T-rex at ")
        self.now = record["start"] - 1
        self.laptop.step()
        self.assertEqual(self.machine.state, "Operational")
        self.to_start()
        self.laptop.step()
        self.assertEqual((self.machine.state, self.machine.selected, self.names()), ("Printing", "t-rex.gcode", ["t-rex.gcode"]))
        self.assertIsNone(self.laptop.step())
        self.assertEqual((later.load(), self.holds, self.missed), (None, {}, []))
        entry, = self.p.history()
        self.assertEqual((entry["copies"], entry["grams"], entry["result"]), (2, 12.5, None))
        self.assertGreaterEqual(entry["at"], record["start"])
        w = watch.Watch(self.p, entry, lambda: self.op, mock.Mock(), lambda: self.now)
        self.assertFalse(w.step())                                  # the watch goes on from there

    def test_the_printers_computer_begins_it_while_the_other_sleeps(self):
        self.schedule()
        self.pc.step()
        self.assertEqual(self.names()[0].split("-")[0], "forge/held")
        self.assertRegex(self.holds["forge"], "^Forge waits to print T-rex at ")
        self.assertEqual(self.laptop.step(), wait.OTHERS)
        self.assertEqual((later.load()["by"], "forge-wait" in self.holds), ("printer", False))
        self.to_start()
        self.pc.step()
        self.assertEqual(self.machine.state, "Printing")
        self.pc.step()
        self.assertEqual(self.holds["forge"], "Forge prints T-rex")
        self.machine.started -= 3 * HOURS                           # and it got ready before the other woke
        self.machine.job()
        self.machine.prints["t-rex.gcode"]["date"] = self.now + 2 * HOURS
        self.now += 5 * HOURS
        self.assertIsNone(self.laptop.step())
        told = mock.Mock()
        told.away.return_value = False
        w = watch.Watch(self.p, self.p.history()[0], lambda: self.op, told, lambda: self.now)
        self.assertTrue(w.step())
        self.assertEqual((self.p.history()[0]["result"], self.missed), ("done", []))

    def test_both_restart(self):
        self.schedule()
        self.pc.step()
        self.restart()
        self.pc.step()
        self.assertIn("forge", self.holds)
        self.to_start(later.GRACE - 10)                             # back just in time
        self.restart()
        self.pc.step()
        self.assertEqual(self.machine.state, "Printing")

    def test_too_late(self):
        for who in (self.laptop, self.pc):
            self.schedule()
            who.step()
            self.to_start(later.GRACE + 10)
            who.step()
            self.laptop.step()
            self.assertEqual((self.missed.pop(), self.machine.state, self.names(), later.load()), ("late", "Operational", [], None))

    def test_the_printers_computer_never_came_back(self):
        self.schedule()
        self.pc.step()
        self.laptop.step()
        self.to_start(later.GRACE + 10)
        self.assertIsNotNone(self.laptop.step())
        self.to_start(later.GRACE + wait.SLACK + 10)
        self.assertIsNone(self.laptop.step())
        self.assertEqual((self.missed, self.names()), (["late"], []))

    def test_something_else_was_printed(self):
        self.schedule()
        self.machine.files["other.gcode"] = b"G28"
        self.machine.prints["other.gcode"] = {"date": self.said + HOURS, "success": True}
        self.to_start()
        self.laptop.step()
        self.assertEqual(self.machine.state, "Operational")
        self.assertIsNone(self.laptop.step())
        self.assertEqual(self.missed, ["used"])

    def test_something_else_is_being_printed(self):
        self.schedule()
        self.pc.step()
        self.op.start(self.p.path("plate.gcode"), "other.gcode")
        self.pc.step()                                              # known at once, not only at its time
        self.assertEqual(self.holds["forge"], "Forge prints other")
        self.assertIsNone(self.laptop.step())
        self.assertEqual((self.missed, self.machine.selected), (["used"], "other.gcode"))

    def test_the_printer_is_off_or_broken(self):
        for state, reason in (("Offline", "off"), ("Error: Thermal runaway", "error")):
            self.machine.state = "Operational"
            self.schedule()
            self.machine.state, self.machine.powered = state, False
            self.to_start()
            with mock.patch.object(octoprint, "CONNECT", 0):
                self.laptop.step()
            self.assertIsNone(self.laptop.step())
            self.assertEqual((self.missed.pop(), self.machine.started, self.names()), (reason, None, []))

    def test_it_goes_off_at_the_last_moment(self):
        self.schedule()
        self.to_start()
        with mock.patch.object(octoprint.OctoPrint, "run", return_value=False):
            self.laptop.step()
        self.assertIsNone(self.laptop.step())
        self.assertEqual((self.missed, self.names()), (["off"], []))

    def test_switched_on_but_not_connected(self):
        self.machine.state = "Offline"
        self.schedule()
        self.assertEqual(self.machine.state, "Operational")
        self.machine.state = "Offline"
        self.to_start()
        self.laptop.step()
        self.assertEqual(self.machine.state, "Printing")

    def test_the_printer_must_be_ready_when_it_is_set(self):
        self.machine.state, self.machine.powered = "Offline", False
        with mock.patch.object(octoprint, "CONNECT", 0), self.assertRaises(PrinterError):
            self.schedule()
        self.assertEqual((later.load(), self.names()), (None, []))

    def test_no_answer(self):
        self.schedule()
        self.laptop.step()
        with mock.patch.object(octoprint.OctoPrint, "look", side_effect=PrinterError("no answer")):
            self.now += HOURS
            self.assertIsNotNone(self.laptop.step())
            self.assertIn("forge-wait", self.holds)
            self.to_start(later.GRACE + 10)
            self.assertIsNone(self.laptop.step())
        self.assertEqual((self.missed, self.holds), (["silent"], {}))

    def test_away_from_home(self):
        """The printer's computer has it: no answer here says nothing of it."""
        self.schedule()
        self.pc.step()
        self.laptop.step()
        made = []
        self.laptop.make_driver = lambda: made.append(1) or self.op
        with mock.patch.object(octoprint.OctoPrint, "look", side_effect=octoprint.Unreachable("no answer")):
            for after in (1, 10 * HOURS, 10 * HOURS + 60):
                self.to_start(after)
                # Not every 5 s for as long as it is away (#4791), nor a new driver each time
                self.assertGreaterEqual(self.laptop.step(), wait.OTHERS)
        self.assertEqual(made, [])                                  # the one from before is kept
        self.assertEqual((self.missed, later.load()["id"]), ([], "t-rex"))

    def test_cancelled(self):
        for taken in (False, True):
            self.schedule()
            if taken:
                self.pc.step()
            self.assertEqual(later.cancel(lambda: self.op, self.now)["name"], "T-rex")
            self.assertEqual((later.load(), self.names()), (None, []))
            self.assertIsNone(self.laptop.step())
            self.pc.step()
            self.assertEqual((self.missed, self.holds), ([], {}))
        with self.assertRaises(later.LaterError):
            later.cancel(lambda: self.op)

    def test_not_cancelled_without_an_answer(self):
        self.schedule()
        with mock.patch.object(octoprint.OctoPrint, "files", side_effect=PrinterError("no answer")):
            with self.assertRaisesRegex(later.LaterError, "may still start"):
                later.cancel(lambda: self.op, self.now)
            self.to_start(later.GRACE + 10)
            later.cancel(lambda: self.op, self.now)                 # nobody begins it any more
        self.assertIsNone(later.load())

    def test_deleted_on_octoprints_page(self):
        self.schedule()
        self.laptop.step()
        self.machine.files.clear()
        self.assertEqual(self.laptop.step(), wait.NEAR)
        self.now += wait.APPEARS
        self.assertIsNone(self.laptop.step())
        self.assertEqual(self.missed, ["gone"])

    def test_one_at_a_time(self):
        self.schedule()
        with self.assertRaisesRegex(later.LaterError, "already"):
            self.schedule()
        later.forget()                                              # as another computer sees it
        with self.assertRaisesRegex(later.LaterError, "another computer"):
            self.schedule()
        self.now += 7 * HOURS                                       # one that nobody came back for
        self.schedule()
        self.assertEqual(len(self.names()), 1)

    def test_an_earlier_print_of_it(self):
        self.machine.files["t-rex.gcode"] = b"old"
        self.machine.prints["t-rex.gcode"] = {"date": self.said - HOURS, "success": True}
        self.machine.selected = self.machine.finished = "t-rex.gcode"
        self.schedule()
        self.laptop.step()
        self.assertEqual(self.p.history(), [])                      # ready already, but not this one
        self.to_start()
        self.laptop.step()
        self.assertEqual((self.machine.state, self.machine.files), ("Printing", {"t-rex.gcode": b"G28\n"}))

    # --- Which computer tells the end (ends.py, #4981) ---

    def begun_by_the_printers_computer(self):
        self.schedule()
        self.pc.step()
        self.to_start()
        self.pc.step()
        self.assertEqual(self.names(), ["forge/end.%d.t-rex.gcode" % self.now, "t-rex.gcode"])
        return self.now

    def ready(self):
        """The print gets ready, two hours after it began."""
        self.machine.started -= 3 * HOURS
        self.machine.job()
        self.machine.prints["t-rex.gcode"]["date"] = self.now + 2 * HOURS
        self.now += 2 * HOURS + 10

    def watch(self, told):
        return watch.Watch(self.p, self.p.history()[0], lambda: self.op, told, lambda: self.now)

    def told(self, at, devices="iPhone-1"):
        return ["forge/told.%d.t-rex.%s.gcode" % (at, devices), "t-rex.gcode"]

    def wakes(self):
        """The computer it was set on wakes after the end: what its watch tells."""
        self.now += 3 * HOURS
        self.assertIsNone(self.laptop.step())
        told = mock.Mock(away=lambda: False)
        self.assertTrue(self.watch(told).step())
        topic, data = told.signal.call_args.args
        self.assertEqual(topic, "forge.print.done")
        return data

    def test_the_printers_computer_tells_the_end_while_the_other_sleeps(self):
        at = self.begun_by_the_printers_computer()
        self.pc.step()
        self.ready()
        self.pc.step()
        self.now += ends.WAIT - 1
        self.pc.step()
        self.assertEqual(self.phone.got, [])                        # left to the other a while
        self.assertEqual(self.holds["forge"], awake.TELLS)          # awake meanwhile
        self.now += 1
        self.pc.step()
        (topic, data), = self.phone.got
        self.assertEqual((topic, data["name"], data["copies"], data["took"]), ("forge.print.done", "T-rex", 2, "2 h 0 min"))
        self.assertEqual(self.names(), self.told(at))
        self.pc.step()
        self.assertEqual((len(self.phone.got), self.holds), (1, {}))
        data = self.wakes()                                         # its own goes to its other devices only
        self.assertEqual((data["told_by"], data["told_to"]), ("printer", ["iPhone-1"]))
        self.assertEqual(self.names(), ["t-rex.gcode"])

    def test_the_computer_it_was_set_on_tells_it_when_awake(self):
        self.begun_by_the_printers_computer()
        self.assertIsNone(self.laptop.step())
        told = mock.Mock(away=lambda: False)
        w = self.watch(told)
        self.assertFalse(w.step())
        self.ready()
        self.pc.step()
        self.assertTrue(w.step())
        topic, data = told.signal.call_args.args
        self.assertEqual((topic, "told_by" in data), ("forge.print.done", False))
        self.now += ends.WAIT
        self.pc.step()
        self.assertEqual((self.phone.got, self.names(), self.holds), ([], ["t-rex.gcode"], {}))

    def test_a_failure_told_as_it_was_seen(self):
        self.begun_by_the_printers_computer()
        self.now += HOURS
        self.machine.breaks("Error: Thermal runaway")
        self.machine.prints["t-rex.gcode"]["date"] = self.now
        self.pc.step()
        self.machine.state = "Operational"                          # reset at the printer meanwhile
        self.now += ends.WAIT
        self.pc.step()
        (topic, data), = self.phone.got
        self.assertEqual((topic, data["reason"], data["message"]), ("forge.print.failed", "printer", "Error: Thermal runaway"))

    def left_to_the_other(self, tried):
        at = self.begun_by_the_printers_computer()
        self.ready()
        self.pc.step()
        self.now += ends.WAIT
        self.pc.step()
        self.pc.step()
        self.assertEqual((len(self.phone.got), self.holds), (tried, {}))     # tried once at most
        self.assertEqual(self.names(), ["forge/end.%d.t-rex.gcode" % at, "t-rex.gcode"])
        self.assertNotIn("told_by", self.wakes())                   # it tells the phone itself, as before
        self.assertEqual(self.names(), ["t-rex.gcode"])

    def test_nobody_to_tell_here(self):
        self.phone.why = "no phone subscribed"                      # or someone at it, Do not disturb, no Companion
        self.left_to_the_other(0)

    def test_a_relay_that_took_nothing(self):
        self.phone.reached = []
        self.left_to_the_other(1)

    def test_a_push_that_failed(self):
        self.phone.fails = ValueError("a broken key")
        self.left_to_the_other(1)

    def test_the_told_rename_fails(self):
        at = self.begun_by_the_printers_computer()
        self.ready()
        self.pc.step()
        self.now += ends.WAIT
        move = octoprint.OctoPrint.move

        def fails_once(op, name, to):
            if to.startswith("forge/told."):
                patched.stop()
                raise PrinterError("OctoPrint doesn't answer")
            return move(op, name, to)
        patched = mock.patch.object(octoprint.OctoPrint, "move", fails_once)
        patched.start()
        self.pc.step()
        self.assertEqual(self.names(), ["forge/telling.%d.t-rex.gcode" % at, "t-rex.gcode"])
        for _ in range(3):
            self.now += ends.WAIT
            self.pc.step()
        self.assertEqual((len(self.phone.got), self.names()), (1, self.told(at)))      # renamed, not pushed again

    def test_an_end_long_ago(self):
        """After a restart of the printer's computer, an end that nobody told: old news."""
        at = self.begun_by_the_printers_computer()
        self.ready()
        self.machine.prints["t-rex.gcode"]["date"] = self.now - ends.STALE - 1
        self.pc.step()
        self.now += ends.WAIT
        self.pc.step()
        self.assertEqual((self.phone.got, self.names()), ([], ["forge/end.%d.t-rex.gcode" % at, "t-rex.gcode"]))

    def test_the_watch_waits_for_a_push_under_way(self):
        at = self.begun_by_the_printers_computer()
        self.ready()
        telling, told = "forge/telling.%d.t-rex.gcode" % at, self.told(at, "iPhone-1_iPad-2")[0]
        self.machine.files[telling] = self.machine.files.pop("forge/end.%d.t-rex.gcode" % at)
        waited = []

        def sleep(seconds):                                         # the push goes meanwhile
            waited.append(seconds)
            self.machine.files[told] = self.machine.files.pop(telling)
        self.assertEqual(ends.told_elsewhere(self.op, "t-rex", at, sleep), ["iPad-2", "iPhone-1"])
        self.assertEqual((waited, self.names()), ([2], ["t-rex.gcode"]))

    def test_a_push_that_never_ended(self):
        at = self.begun_by_the_printers_computer()
        self.ready()
        self.machine.files["forge/telling.%d.t-rex.gcode" % at] = self.machine.files.pop("forge/end.%d.t-rex.gcode" % at)
        self.restart()
        self.pc.step()                                              # the printer's computer stopped in the middle
        self.assertEqual(self.names(), ["forge/end.%d.t-rex.gcode" % at, "t-rex.gcode"])
        self.machine.files["forge/telling.%d.t-rex.gcode" % at] = self.machine.files.pop("forge/end.%d.t-rex.gcode" % at)
        waited = []
        self.assertIsNone(ends.told_elsewhere(self.op, "t-rex", at, waited.append))     # nor came back: told here
        self.assertEqual((len(waited), self.names()), (ends.TELLING // 2, ["t-rex.gcode"]))

    def test_devices_that_fit_in_its_name(self):
        many = ["%08d-aaaa-bbbb-cccc-dddddddddddd" % n for n in range(9)]
        path = ends.path("told", 1700000000, "t-rex", many)
        self.assertLessEqual(len(path) - len(later.FOLDER) - 1, ends.NAME_MAX)
        (kind, at, id, devices), = ends.marks(mock.Mock(files=lambda folder: [os.path.basename(path)]))
        self.assertEqual((kind, at, id, devices), ("told", 1700000000, "t-rex", tuple(many[:len(devices)])))
        self.assertGreater(len(devices), 3)

    def test_a_start_late_by_its_grace(self):
        self.schedule()
        self.pc.step()
        self.to_start(later.GRACE - 10)                             # its awake service came back only now
        self.pc.step()
        self.ready()
        self.pc.step()
        self.now += ends.WAIT
        self.pc.step()
        self.assertEqual(len(self.phone.got), 1)
        self.assertEqual(self.wakes()["told_by"], "printer")        # the watch's begin is the planned start

    def test_a_mark_nobody_came_for(self):
        at = self.begun_by_the_printers_computer()
        self.ready()
        self.pc.step()
        self.now += ends.WAIT
        self.pc.step()
        self.now = at + ends.KEEP
        self.pc.step()
        self.assertEqual(self.names(), self.told(at))
        self.now += 1
        self.pc.step()
        self.assertEqual(self.names(), ["t-rex.gcode"])

if __name__ == "__main__":
    unittest.main()
