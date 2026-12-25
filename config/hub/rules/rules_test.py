"""The reminders' service on the Hub (server.py, due.py; #5733; rulescase.py says with what): with the computer asleep the
phone gets a reminder a minute past its time, once, with its id and its computer's name, and the computer shows it on
waking without the phone hearing again. A relay away, no phone, a restart between the push and its note, a Hub away, put
back or another one.

    .github/ci/check.py --test config/hub/rules/rules_test.py
"""
import hashlib
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rulescase import Case, Computer, server, testhub  # noqa: E402  first: it puts phones.py on the path
import due  # noqa: E402
import shelf  # noqa: E402


class AsleepTest(Case):
    def test_the_phone_gets_it_once_a_minute_past_its_time(self):
        r = self.a.add("Tea")
        self.a.only()
        self.now = r["at_unix"] + 30
        self.rounds()
        self.assertEqual([], self.relay.sent, "its computer still has the minute")
        self.now = r["at_unix"] + 61
        self.rounds()
        self.assertEqual([("a", {"title": "Reminder", "body": "Tea", "app": "remind", "remind": r["id"],
                                 "host": self.host})], self.relay.sent)
        self.now += 3600
        self.rounds()
        self.svc = self.service()       # a restart reads from the Hub what was told
        self.rounds()
        self.assertEqual(1, len(self.relay.sent))

    def test_the_wait_is_until_the_next_one(self):
        r = self.a.add("Tea")
        self.a.only()
        self.svc.follow()
        self.now = r["at_unix"]
        self.assertEqual(([], 60), due.plan(self.svc.files, self.now))

    def test_only_that_computers_phones(self):
        b = Computer("b", self.hub.url)
        self.addCleanup(b.close)
        b.only()        # both are this machine's name in the test, so b's push file is a's: told by which key signs
        r = self.a.add("Tea")
        self.a.only()
        files = {"push/one.json": {"key": "K1", "subs": {"phone": {"endpoint": "https://x/1"}}},
                 "push/two.json": {"key": "K2", "subs": {"phone": {"endpoint": "https://x/2"}}}}
        pushes = server.phones.Pushes(lambda: due.push_files(files), self.relay)
        pushes.key = lambda pem: pem
        pushes.push(server.phones.content(server.phones.reminder(r["id"], "Tea", "two")), "two")
        self.assertEqual(["2"], [e for e, _ in self.relay.sent])

    def test_a_late_one_shows_on_waking_and_the_phone_isnt_told_again(self):
        r = self.a.add("Tea")
        at = self.a.sleep_past(r["id"])
        self.rounds()
        self.assertEqual(1, len(self.relay.sent))
        self.a.fire(r["id"])
        self.assertEqual({r["id"]}, set(self.a.lists()[0]), "open here until done")
        came = self.a.came()
        self.assertEqual([("hub", ["phone"])], [(c["told_by"], c["told_to"]) for c in came])
        self.assertEqual(at, self.a.folder("sent")[r["id"]]["at"])
        self.a.only()
        self.assertEqual([], self.on_hub("waiting"))
        self.now += 2 * 24 * 3600       # and the Hub's own note of it goes in time
        self.rounds()
        self.assertEqual([], self.on_hub("sent"))

    def test_a_restart_at_login_asks_the_hub_too(self):
        r = self.a.add("Tea")
        self.a.sleep_past(r["id"], 4000)
        self.rounds()
        self.answer(r["id"], "done")
        self.a.remind("restore")
        self.assertEqual(({}, {}), self.a.lists())
        self.assertEqual([], self.a.came())


class ServiceTest(Case):
    def run_until(self, stop, pause, tick=0):
        """The service's own loop, each round `tick` seconds later, until stop(); a hundred rounds are a test that
        waits for what never comes."""
        rounds = []

        def ended():
            rounds.append(1)
            self.now += tick
            self.assertLess(len(rounds), 100)
            return stop()
        self.svc.run(stop=ended, pause=pause)

    def due(self):
        r = self.a.add("Tea")
        self.a.only()
        self.now = r["at_unix"] + 61
        return r

    def test_a_relay_away_is_tried_again_in_a_minute(self):
        self.due()
        self.relay.code = 500
        self.rounds()
        self.assertEqual(1, len(self.relay.sent), "not at once again")
        self.relay.code = 201
        self.now += server.AGAIN + 1
        self.rounds()
        self.assertEqual(2, len(self.relay.sent))
        self.now += server.AGAIN + 1
        self.rounds()
        self.assertEqual(2, len(self.relay.sent))

    def test_a_stop_between_the_note_and_the_push_sends_it_again(self):
        r = self.due()
        self.svc.follow()
        self.svc.write("sent/%s/%s.json" % (self.host, r["id"]), {"id": r["id"], "at": r["at_unix"], "sent": 1, "to": []})
        self.svc = self.service()
        self.rounds()
        self.assertEqual(1, len(self.relay.sent))

    def test_nothing_goes_when_its_note_cant_be_written(self):
        r = self.due()
        self.hub.mem.refuse.add("sent/%s/%s.json" % (self.host, r["id"]))
        waits = []
        self.run_until(lambda: len(waits) > 2, waits.append, tick=server.AGAIN + 1)
        self.assertEqual([], self.relay.sent)

    def test_files_made_to_break_it(self):
        """One device's file mustn't keep the others' reminders from the phone: nested too deep, a time that is text"""
        self.due()
        host = "sent/%s/" % self.host
        for name, body in (("deep.json", b"[" * 60000), ("text.json", b'{"id": "text", "at": 1, "sent": "x", "to": []}')):
            self.svc.hub.put("remind", host + name, body, 0, hashlib.sha256(body).hexdigest())
        waits = []
        self.run_until(lambda: len(self.relay.sent) > 0, waits.append, tick=1)
        self.assertEqual((1, []), (len(self.relay.sent), waits), "at once, with no error to wait after")

    def test_no_phone_is_no_error(self):
        os.unlink(os.path.join(self.a.home, ".local/state/nightdrive/companion-push.json"))
        self.a.only()           # refreshed after this sync, sent with the next
        self.due()
        self.rounds()
        self.assertEqual([], self.relay.sent + self.on_hub("sent"))

    def test_only_the_service_named_tells(self):
        """One left on a machine the service has moved from, at the same minute."""
        self.due()
        old = self.service("0ld")
        self.svc.follow()
        old.follow()
        old.round()
        self.assertEqual([], self.relay.sent)
        self.svc.round()
        old.round()
        self.assertEqual(1, len(self.relay.sent))
        self.a.put("service.json", dict(self.svc.files["service.json"], service="0ld"))
        self.a.only()
        self.rounds()
        self.assertFalse(self.svc.was)
        self.assertEqual(1, len(self.relay.sent))

    def test_too_old_isnt_told(self):
        r = self.due()
        self.now = r["at_unix"] + due.OLD + 1
        self.rounds()
        self.assertEqual([], self.relay.sent)

    def test_the_hub_away_and_back(self):
        self.due()
        port = self.hub.server.server_address[1]
        self.hub.stop()
        waits, state = [], {}

        def pause(s):
            waits.append(s)
            if len(waits) == 2:
                state["hub"] = testhub.TestHub(port)
                state["hub"].mem = state["hub"].handler.mem = self.hub.mem
                self.hub.mem.closed = False
        self.run_until(lambda: bool(self.relay.sent), pause)
        state["hub"].stop()
        self.assertEqual([2, 5], waits)

    def test_a_hub_away_for_long_stops_the_rules(self):
        """It may have moved, with another service there running them: one left behind goes quiet."""
        given = []
        shelf.LEFT, left = -1, shelf.LEFT
        self.addCleanup(setattr, shelf, "LEFT", left)
        self.svc.runner.stop = given.append

        def away():
            raise server.hubclient.Offline("gone")
        turns = iter([False, False, True])
        self.svc.keep(away, lambda: next(turns), lambda s: None)
        self.assertEqual(1, len(given), "once")

    def test_another_hub_there_gets_nothing(self):
        self.due()
        self.hub.replace()
        waits = []
        self.run_until(lambda: len(waits) > 1, waits.append)
        self.assertEqual([], self.relay.sent)
        self.assertEqual({}, self.hub.live("remind"))

    def test_a_hub_put_back_is_read_anew(self):
        snap = self.hub.snapshot()
        for i in range(3):
            self.a.add("Tea %d" % i)
        self.a.only()
        self.svc.round()
        self.hub.restore(snap, same_id=True)
        self.svc.fresh = True           # as after the connection broke
        self.svc.round()
        self.assertEqual([], [p for p in self.svc.files if p.startswith("waiting/")])


if __name__ == "__main__":
    unittest.main()
