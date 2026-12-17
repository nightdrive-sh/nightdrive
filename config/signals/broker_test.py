#!/usr/bin/env python3
"""The signal bus (#3751): `python3 config/signals/broker_test.py`. A broker of its own in a throwaway dir (testbus.py):
a datagram and a stream emit reach the watchers whose patterns match, and only those; recent and state answer from
memory; a request is answered go at once and passes as a signal; bad input gets an error and the connection stays;
a flood of one topic is cut to the limit without touching another; the sockets are 0600 and go when it stops.
What once ended it (a rule without an id, text that isn't UTF-8, deep JSON: #4684) doesn't, and the next signal passes.
The command line (hypr/scripts/signals) too: emit, its request, recent and state, and what it does with no bus."""
import json
import os
import socket
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import broker  # noqa: E402
import request  # noqa: E402
from testbus import Bus  # noqa: E402


def read(f, n=1):
    return [json.loads(f.readline()) for _ in range(n)]


class BrokerTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()

    def tearDown(self):
        self.bus.stop()

    def test_sockets_are_private(self):
        for name in ("signals.sock", "emit.sock"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.bus.dir, name)).st_mode), 0o600)

    def test_datagram_reaches_matching_watchers_only(self):
        _, mail = self.bus.watcher(["mail.*"])
        _, everything = self.bus.watcher()
        self.bus.datagram({"t": "user.x", "data": {"a": 1}})
        self.bus.datagram({"t": "mail.new", "src": "mail", "data": {"from": "matti@example.com"}})
        got = read(mail)[0]
        self.assertEqual((got["t"], got["kind"], got["src"], got["data"]), ("mail.new", "event", "mail",
                                                                              {"from": "matti@example.com"}))
        self.assertEqual(got["v"], 1)
        self.assertEqual(len(got["id"]), 8)
        self.assertEqual([m["t"] for m in read(everything, 2)], ["user.x", "mail.new"])

    def test_stream_emit_and_errors_keep_the_connection(self):
        _, w = self.bus.watcher(["user.*"])
        s, f = self.bus.stream()
        with s, f:
            self.bus.send(f, {"op": "emit", "msg": {"t": "Bad Topic"}})
            self.assertFalse(read(f)[0]["ok"])
            f.write(b"not json\n")
            f.flush()
            self.assertIn("JSON", read(f)[0]["error"])
            self.bus.send(f, {"op": "emit", "msg": {"t": "user.ok", "data": {"n": 2}}})
            self.assertEqual(read(w)[0]["data"], {"n": 2})
            self.bus.send(f, {"op": "watch", "patterns": ["Mail.*"]})
            self.assertIn("patterns", read(f)[0]["error"])

    def test_recent_and_state(self):
        for i in range(5):
            self.bus.datagram({"t": "user.n", "data": {"i": i}})
        self.bus.datagram({"t": "power.ac", "kind": "state", "data": {"on": False}})
        self.bus.datagram({"t": "power.ac", "kind": "state", "data": {"on": True}})
        time.sleep(0.1)
        got = self.bus.ask({"op": "recent", "n": 3, "patterns": ["user.*"]})["signals"]
        self.assertEqual([m["data"]["i"] for m in got], [2, 3, 4])
        state = self.bus.ask({"op": "state"})["signals"]
        self.assertEqual([(m["t"], m["data"]) for m in state], [("power.ac", {"on": True})])

    def test_request_goes_at_once_and_is_seen(self):
        _, w = self.bus.watcher(["*.request"])
        os.environ["XDG_RUNTIME_DIR"] = self.bus.root
        answer, why = request.ask("sleep.request", '{"by":"test"}', "test")
        self.assertEqual((answer, why), ("go", "nothing held it"))
        seen = read(w)[0]
        self.assertEqual((seen["t"], seen["kind"], seen["data"]), ("sleep.request", "request", {"by": "test"}))

    def test_request_without_a_bus_goes(self):
        os.environ["XDG_RUNTIME_DIR"] = "/nonexistent"
        self.assertEqual(request.ask("sleep.request"), ("go", "no bus"))

    def test_a_request_as_a_plain_signal_is_refused(self):
        s, f = self.bus.stream()
        with s, f:
            self.bus.send(f, {"op": "emit", "msg": {"t": "sleep.request"}})
            self.assertIn("stream", read(f)[0]["error"])

    def test_flood_is_cut_per_topic(self):
        _, w = self.bus.watcher(["user.*"])
        for i in range(100):
            self.bus.datagram({"t": "user.flood", "data": {"i": i}})
        self.bus.datagram({"t": "user.other"})
        got = []
        while True:
            m = read(w)[0]
            if m["t"] == "user.other":
                break
            got.append(m)
        self.assertLessEqual(len(got), broker.FLOOD_RATE + 2)       # the burst, and what a few ms refilled
        self.assertGreaterEqual(len(got), broker.FLOOD_RATE)
        self.assertIn("flood: user.flood", self.bus.stop())

    def test_a_state_flood_ends_on_its_last_value(self):
        _, w = self.bus.watcher(["user.*"])
        t = time.monotonic()
        for i in range(100):
            self.bus.datagram({"t": "user.level", "kind": "state", "key": "sink", "data": {"i": i}})
        got = []
        while not got or got[-1]["data"]["i"] != 99:
            got.append(read(w)[0])
        self.assertLess(time.monotonic() - t, 3)          # the held one came within a period, not a timeout
        self.assertLess(len(got), 60)                      # coalesced: far fewer than sent, however slow the run
        self.assertEqual(got[-1]["key"], "sink")
        state = self.bus.ask({"op": "state", "patterns": ["user.level"]})["signals"]
        self.assertEqual([m["data"]["i"] for m in state], [99])
        self.assertNotIn("flood", self.bus.stop())

    def test_key_from_the_catalogue(self):
        _, w = self.bus.watcher(["display.*"])
        self.bus.datagram({"t": "display.added", "data": {"name": "DP-1"}})
        self.bus.datagram({"t": "display.added", "key": "own", "data": {"name": "DP-2"}})
        self.assertEqual([m.get("key") for m in read(w, 2)], ["DP-1", "own"])
        self.assertEqual(self.bus.ask({"op": "reload"}), {"ok": True})

    def test_stop_removes_the_sockets(self):
        self.bus.proc.terminate()
        self.bus.proc.wait(5)
        self.assertEqual(os.listdir(self.bus.dir), [])


class SurvivesTest(unittest.TestCase):
    """One bad message or rule never ends the bus (#4684): after each, the same process passes the next signal."""

    def setUp(self):
        self.bus = Bus()
        self.addCleanup(self.bus.stop)

    def alive(self):
        _, w = self.bus.watcher(["user.next"])
        self.bus.datagram({"t": "user.next", "data": {"n": 1}})
        self.assertEqual(read(w)[0]["data"], {"n": 1})
        self.assertIsNone(self.bus.proc.poll())

    def raw(self, data):
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(data, os.path.join(self.bus.dir, "emit.sock"))

    def test_bad_rules_in_the_file(self):
        do = [{"type": "alarm", "text": "It came"}]
        os.makedirs(os.path.dirname(self.bus.rules_file()))
        rules = [{"on": "user.x", "do": do, "label": "by hand"}, {"id": 5, "on": "user.x", "do": do}, 7,
                 {"id": "type", "on": "user.x", "do": [{"type": []}]},
                 {"id": "when", "on": "user.x", "do": do, "created": "today"}, {"id": "good", "on": "user.x", "do": do}]
        with open(self.bus.rules_file(), "w") as f:
            json.dump({"rules": rules}, f)
        self.bus.start()             # it read the file at its start, where a crash would come again at each restart
        self.alive()
        self.bus.write_rules(rules)
        _, w = self.bus.watcher(["rule.fired"])
        self.bus.datagram({"t": "user.x"})
        self.assertEqual({m["data"]["rule"] for m in read(w, 2)}, {"when", "good"})
        self.alive()
        err = self.bus.stop()
        self.assertEqual(err.count("(by hand) left out: id: text"), 1, err)     # told, and once for the two reads

    def test_a_rules_file_of_another_shape(self):
        self.bus.start()
        for rules in (None, 5, {"a": 1}):
            self.bus.write_rules(rules)
        with open(os.path.join(os.path.dirname(self.bus.rules_file()), "rules-defaults.json"), "w") as f:
            f.write('{"muted": null}')
        time.sleep(1.2)              # the engine's next look at that file
        self.alive()

    def test_lone_surrogate(self):
        self.bus.start()
        _, w = self.bus.watcher(["user.*"])
        self.bus.datagram({"t": "user.file", "data": {"name": "k\udce4ynti.pdf", "\udcff": ["\ud800"]}})
        self.bus.datagram({"t": "user.level", "kind": "state", "key": "\udcff", "data": {"name": "\udcff"}})
        self.assertEqual([m["data"] for m in read(w, 2)], [{"name": "k?ynti.pdf", "?": ["?"]}, {"name": "?"}])
        self.assertEqual(len(self.bus.ask({"op": "recent"})["signals"]), 2)
        self.assertEqual(self.bus.ask({"op": "alarm", "text": "\udcff came"})["alarm"]["text"], "? came")
        saved = os.path.join(self.bus.dir, "states.json")
        end = time.monotonic() + 5
        while not os.path.exists(saved) and time.monotonic() < end:
            time.sleep(0.05)
        with open(saved) as f:
            self.assertEqual(json.load(f)["states"][0]["key"], "?")
        self.alive()

    def test_an_alarm_that_is_not_text(self):
        self.bus.start()
        for bad in ({"title": 5}, {"text": ["x"]}, {"text": "x", "label": {}}):
            self.assertIn("are text", self.bus.ask({"op": "alarm", **bad})["error"])
        self.assertEqual(self.bus.ask({"op": "alarms"})["alarms"], [])
        self.alive()

    def test_deep_json(self):
        self.bus.start()
        self.raw(b"[" * 60000)
        self.raw(b'{"t":"user.deep","data":{"a":' + b"[" * 500 + b"]" * 500 + b"}}")   # json.loads takes this one
        s, f = self.bus.stream()
        with s, f:
            f.write(b"[" * 60000 + b"\n")
            f.flush()
            self.assertFalse(read(f)[0]["ok"])
        self.alive()
        self.assertEqual([m["t"] for m in self.bus.ask({"op": "recent"})["signals"]], ["user.next"])

    def test_the_unforeseen(self):
        """Any error in handling a command is told to its client and the journal; SIGTERM's SystemExit isn't caught."""
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"HOME": d}), \
                mock.patch.object(broker, "log") as log:
            b = broker.Broker(d)
            here, there = socket.socketpair()
            with here, there:
                there.settimeout(2)
                b.clients[here] = broker.Client(here)
                with mock.patch.object(b, "request", side_effect=KeyError("x" * 5000)):
                    there.sendall(b'{"op":"request","msg":{}}\n')
                    b.on_client(here, broker.selectors.EVENT_READ)
                got = json.loads(there.recv(65536))
                self.assertEqual((got["ok"], got["answer"]), (False, "go"))     # the Sleep button still sleeps
                self.assertIn("KeyError", log.call_args[0][0])
                self.assertLess(len(log.call_args[0][0]), 400)
                with mock.patch.object(b, "publish", side_effect=SystemExit(0)), self.assertRaises(SystemExit):
                    b.guard("a datagram", b.datagram, b"{}")


class CliTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()

    def tearDown(self):
        self.bus.stop()

    def test_no_bus(self):
        r = self.bus.cli("emit", "user.x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't running", r.stderr)
        self.assertEqual(self.bus.cli("emit", "user.x", "-q").stderr, "")
        r = self.bus.cli("emit", "sleep.request")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "go"))
        self.assertIn("no bus", r.stderr)

    def test_bad_input_is_refused_before_sending(self):
        self.assertEqual(self.bus.cli("emit", "Mail.New").returncode, 2)
        self.assertEqual(self.bus.cli("emit", "user.x", "n:=nope").returncode, 2)
        self.assertEqual(self.bus.cli("emit", "user.x", "--json", "[1]").returncode, 2)
        self.assertEqual(self.bus.cli("emit", "user.x", "plain").returncode, 2)

    def test_emit_recent_state(self):
        self.bus.start()
        _, w = self.bus.watcher()
        r = self.bus.cli("emit", "user.test", "text=hello world", "n:=5", 'q="quoted"', "--src", "me")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = read(w)[0]
        self.assertEqual((got["t"], got["src"], got["data"]), ("user.test", "me",
                                                               {"text": "hello world", "n": 5, "q": '"quoted"'}))
        self.bus.cli("emit", "dnd", "on:=true", "--state", "--key", "here")
        self.bus.cli("emit", "user.json", "--json", '{"list": [1, 2]}')
        self.assertEqual(read(w, 2)[1]["data"], {"list": [1, 2]})
        recent = json.loads(self.bus.cli("recent", "-n", "2", "--json").stdout)["signals"]
        self.assertEqual([m["t"] for m in recent], ["dnd", "user.json"])
        state = json.loads(self.bus.cli("state", "--json").stdout)["signals"]
        self.assertEqual([(m["t"], m["kind"], m["key"]) for m in state], [("dnd", "state", "here")])
        self.assertIn("dnd [here] [state]", self.bus.cli("state").stdout)
        text = self.bus.cli("recent").stdout
        self.assertIn(" user.test  ", text)       # catalogued: no ?
        self.bus.cli("emit", "nobody.knows")
        self.assertIn("?nobody.knows", self.bus.cli("recent", "-n", "1").stdout)

    def test_watch_recent_first_then_live(self):
        # Logs follows signals with it: the last N asked on the watch's own connection, nothing lost between (#4805)
        import subprocess
        from testbus import CLI
        self.bus.start()
        for t in ("user.a", "user.b", "lock.x"):
            self.assertEqual(self.bus.cli("emit", t).returncode, 0)
        p = subprocess.Popen([CLI, "watch", "user.*", "--json", "--recent", "1"], env=self.bus.env,
                             stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(json.loads(p.stdout.readline())["t"], "user.b")
            self.bus.cli("emit", "user.c")
            self.assertEqual(json.loads(p.stdout.readline())["t"], "user.c")
        finally:
            p.terminate()
            p.communicate(timeout=5)

    def test_an_argument_that_is_not_utf8(self):
        self.bus.start()
        _, w = self.bus.watcher(["user.*", "lock.request"])
        for args in (["user.file"], ["user.file", "--key", b"\xff"], ["lock.request"]):
            r = self.bus.cli("emit", *args, b"name=k\xe4ynti.pdf")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(read(w)[0]["data"], {"name": "k?ynti.pdf"})

    def test_request_answer(self):
        self.bus.start()
        r = self.bus.cli("emit", "lock.request", "by=test", "--json-out")
        self.assertEqual((r.returncode, json.loads(r.stdout)), (0, {"answer": "go", "why": "nothing held it"}))


if __name__ == "__main__":
    unittest.main()
