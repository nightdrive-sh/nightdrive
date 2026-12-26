"""A computer's side of the reminders on the Hub (config/signals/remind_hub.py, config/hypr/scripts/remind_answers.py,
config/hub/lib/remind_rule.py; #5733; rulescase.py says with what): one told here isn't told by the Hub, a cancelled one
never comes, nothing stays there once the service is off or the Hub left; and the phone's Done and Later that came
through the Hub are done here before a late one is shown.

    .github/ci/check.py --test config/hub/rules/computer_test.py
"""
import hashlib
import hmac
import json
import os
import socket
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rulescase import REPO, SIGNALS, Case, Computer, testhub  # noqa: E402  first: it puts phones.py on the path
import due  # noqa: E402


class AwakeTest(Case):
    def test_told_here_the_hub_sends_nothing(self):
        r = self.a.add("Tea")
        self.a.only()
        self.assertEqual(1, len(self.on_hub("waiting")))
        self.a.fire(r["id"])
        self.a.only()
        self.now = r["at_unix"] + 61
        self.rounds()
        self.assertEqual([], self.relay.sent)
        self.assertEqual(1, len(self.a.came()))
        self.assertNotIn("told_by", self.a.came()[0], "Companion sends this one")

    def test_a_cancelled_one_never_comes(self):
        r = self.a.add("Tea")
        self.a.only()
        self.svc.follow()
        self.now = r["at_unix"] + 61
        self.a.remind("cancel", r["id"])
        self.a.only()                   # the service's own look at the Hub is older than this
        self.rounds()
        self.assertEqual([], self.relay.sent)

    def test_removed_as_a_rule_never_comes(self):
        r = self.a.add("Tea")
        self.a.only()
        subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); import rules_store; "
                        "rules_store.remove(%r)" % (SIGNALS, "remind-" + r["id"])], env=self.a.env, check=True)
        self.assertEqual({}, self.a.folder("waiting"))

    def test_a_wakes_reminder_doesnt_go_to_the_hub(self):
        self.a.remind("add", "wake", "Stretch")
        self.a.only()
        self.assertEqual([], self.on_hub("waiting"))

    def test_another_computer_hears_of_the_service_and_puts_its_own_there(self):
        b = Computer("b", self.hub.url)
        self.addCleanup(b.close)
        self.assertTrue(b.folder("push"), "its join brought service.json, and its phones went at once")
        r = b.add("Coffee")
        b.only()
        self.assertEqual(["waiting/%s/%s.json" % (self.host, r["id"])], self.on_hub("waiting"))

    def test_under_the_lock_the_phone_hears_once(self):
        """It goes as it starts to wait for the unlock; the banner after it says that the phone knows."""
        r = self.a.add("Tea")
        script = ("import os, sys; sys.path[:0] = [%r]; import actions, rules_rows, rules_store\n"
                  "actions.UNLOCK_POLL = 0\n"
                  "seen = iter([True, True, False])\n"
                  "actions.screen_locked = lambda: next(seen, False)\n"
                  "actions.run_job(rules_store.read()[0], {'t': 'timer.fired', 'data': {}})" % SIGNALS)
        subprocess.run([sys.executable, "-I", "-c", script], env=self.a.env, check=True, capture_output=True)
        self.assertEqual([None, "lock"], [c.get("told_by") for c in self.a.came()])
        self.assertEqual({r["id"]}, set(self.a.lists()[0]))

    def test_off_takes_everything_away(self):
        self.a.add("Tea")
        self.a.only()
        os.unlink(self.a.path("service.json"))
        self.a.only()
        self.a.only()
        self.assertEqual({}, self.hub.live("remind"))
        self.a.add("Coffee")
        self.a.only()
        self.assertEqual({}, self.hub.live("remind"))

    def test_leaving_the_hub_takes_its_reminders_along(self):
        self.a.add("Tea")
        self.a.only()
        self.a.run("leave")
        self.assertEqual([], self.on_hub("waiting") + self.on_hub("push"))
        self.assertEqual({}, self.a.folder("waiting"))


    def test_another_hub_has_no_service_and_the_same_one_still_has(self):
        self.a.add("Tea")
        self.a.only()
        self.a.run("leave")
        other = testhub.TestHub()
        self.addCleanup(other.stop)
        self.a.run("join", other.url)
        self.a.only()
        self.assertEqual({}, other.live("remind"))
        self.assertFalse(json.loads(self.a.run("status", "--json").stdout)["reminders"]["on"])
        self.a.run("leave")
        self.a.run("join", self.hub.url)
        self.a.only()
        self.assertIn("service.json", self.hub.live("remind"), "leaving isn't `rules off` for the others")
        self.assertEqual(1, len(self.on_hub("waiting")))
        self.assertTrue(json.loads(self.a.run("status", "--json").stdout)["reminders"]["on"])

    def test_joining_another_hub_takes_no_one_elses_reminders_there(self):
        self.a.put("waiting/other/abcd1234.json", {"id": "abcd1234", "at": int(time.time()) + 600, "message": "Others'"})
        self.a.put("push/other.json", {"key": "K", "subs": {}})
        self.a.only()
        self.assertIn("waiting/other/abcd1234.json", self.hub.live("remind"))
        other = testhub.TestHub()
        self.addCleanup(other.stop)
        self.a.run("join", other.url)           # without leaving first
        self.a.only()
        self.assertEqual({}, other.live("remind"))
        self.assertIn("service.json", self.hub.live("remind"))

    def test_a_sync_that_waited_while_the_hub_was_left_brings_nothing_back(self):
        """One the timer started before `hub leave`: it had read hub.json already."""
        script = ("import sys; sys.path.insert(0, %r); import cli, settings\n"
                  "real = settings.load_config\n"
                  "calls = []\n"
                  "def config():\n"
                  "    calls.append(1)\n"
                  "    if len(calls) == 1: return real()\n"
                  "    if len(calls) == 2: settings.forget_config(); cli.apps.rules()['remind'].forget()\n"
                  "    return real()\n"
                  "settings.load_config = config\n"
                  "print(sorted(cli.run_sync().get('skipped')))" % os.path.join(REPO, "config/hub/lib"))
        r = subprocess.run([sys.executable, "-I", "-c", script], env=self.a.env, capture_output=True, text=True)
        self.assertEqual("['remind']\n", r.stdout, r.stderr)
        self.assertFalse(os.path.exists(self.a.path("")))

    def test_a_long_sync_of_the_others_doesnt_hold_it(self):
        r = self.a.add("Tea")
        with self.a.locked("lock"):
            self.a.only()
            self.assertEqual(1, len(self.on_hub("waiting")))
            self.a.sleep_past(r["id"])
            self.rounds()
            self.answer(r["id"], "done")
            self.a.fire(r["id"])
        self.assertEqual(({}, {}), self.a.lists())
        self.assertEqual([], self.a.came())

    def test_a_whole_sync_goes_on_beside_its_own(self):
        self.a.add("Tea")
        self.a.only()
        before = json.loads(self.a.run("status", "--json").stdout)["collections"]["remind"]
        with self.a.locked("lock-remind"):
            self.assertEqual(0, self.a.run("sync").returncode)
            self.assertEqual(["remind"], self.status()["skipped"], "so that the live service syncs again")
        st = json.loads(self.a.run("status", "--json").stdout)
        self.assertEqual(("ok", before), (st["state"], st["collections"]["remind"]))
        self.a.run("sync")
        self.assertNotIn("skipped", self.status())

    def status(self):
        with open(os.path.join(self.a.home, ".local/state/nightdrive/hub/status.json")) as f:
            return json.load(f)


class AnswerTest(Case):
    def test_later_to_a_comeback_that_waits_for_the_unlock(self):
        """Through the Hub, and straight to the computer (`remind later`)."""
        for straight in (False, True):
            r = self.a.add("Tea")
            self.a.fire(r["id"])
            self.a.remind("closed", r["id"])        # back in an hour
            self.a.set_at(r["id"], int(time.time()) - 5)
            at = int(time.time()) + 900

            def later():
                if straight:
                    self.a.remind("later", r["id"], "15")
                else:
                    self.answer(r["id"], "later", at)
                    self.a.only()
            self.a.behind_the_lock(r["id"], later)
            open_, waiting = self.a.lists()
            self.assertNotIn(r["id"], open_)
            self.assertAlmostEqual(at, waiting[r["id"]]["at_unix"], delta=10)

    def test_the_phones_answer_straight_to_the_computer_while_it_is_locked(self):
        r = self.a.add("Tea")
        self.assertIn("No open reminder", self.a.remind("done", r["id"], ok=False).stderr, "it hasn't come")
        self.a.set_at(r["id"], int(time.time()) - 5)
        got = []
        self.a.behind_the_lock(r["id"], lambda: got.append(self.a.remind("done", r["id"], "--json")))
        self.assertEqual("Tea", got[0]["done"]["message"])
        self.assertEqual(({}, {}), self.a.lists())
        r = self.a.add("Coffee")
        self.a.set_at(r["id"], int(time.time()) - 5)
        self.a.behind_the_lock(r["id"], lambda: self.a.remind("later", r["id"], "15"))
        open_, waiting = self.a.lists()
        self.assertEqual(({}, {r["id"]}), (open_, set(waiting)))

    def test_the_phones_answer_straight_to_a_computer_that_slept_past_it(self):
        """The phone has it from the Hub; here it is told only after the Hub is asked, or after a start at the unlock."""
        for answer in (["done"], ["later", "15"]):
            r = self.a.add("Tea")
            self.assertIn("No open reminder", self.a.remind(answer[0], r["id"], *answer[1:], ok=False).stderr)
            self.a.sleep_past(r["id"])
            self.a.remind(answer[0], r["id"], *answer[1:])
            self.a.fire(r["id"])
            open_, waiting = self.a.lists()
            self.assertEqual(({}, {r["id"]} if answer[1:] else set()), (open_, set(waiting)))
            self.assertEqual([], self.a.came())

    def test_a_later_whose_timer_doesnt_start_says_so(self):
        r = self.a.add("Tea")
        self.a.sleep_past(r["id"])
        with open(os.path.join(self.a.home, "bin/systemd-run"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        self.assertIn("The timer didn't start", self.a.remind("later", r["id"], "15", ok=False).stderr)
        self.assertEqual({r["id"]}, set(self.a.lists()[1]), "it still waits")

    def test_later_while_it_waits_for_the_unlock_comes_at_its_new_time(self):
        for add in (["10"], ["wake"]):
            r = self.a.remind("add", *add, "Tea", "--json")
            at = int(time.time()) + 900

            def later():
                self.answer(r["id"], "later", at)
                self.a.only()
            self.a.set_at(r["id"], int(time.time()) - 5)
            self.a.behind_the_lock(r["id"], later)
            open_, waiting = self.a.lists()
            self.assertEqual(({}, at), (open_, waiting[r["id"]]["at_unix"]), add)
            self.a.only()
            self.assertIn("waiting/%s/%s.json" % (self.host, r["id"]), self.on_hub("waiting"), "from the Hub too")

    def test_done_while_an_event_waits_for_the_unlock(self):
        r = self.a.remind("add", "wake", "Stretch", "--json")

        def done():
            self.answer(r["id"], "done")
            self.a.only()
        self.a.behind_the_lock(r["id"], done)
        self.assertEqual(({}, {}), self.a.lists())

    def test_done_before_the_unlock_that_comes_after_it(self):
        """The phone heard as it began to wait, long before it opened here."""
        opened = os.path.join(self.a.home, ".local/state/nightdrive/reminders-open.json")
        for add in (["10"], ["wake"]):
            r = self.a.remind("add", *add, "Tea", "--json")
            self.a.set_at(r["id"], int(time.time()) - 5)        # on time, so not one the Hub is asked about
            self.a.behind_the_lock(r["id"], lambda: None)
            with open(opened) as f:
                rows = json.load(f)
            rows["reminders"][0]["came"] += 600                 # the unlock was ten minutes later
            with open(opened, "w") as f:
                json.dump(rows, f)
            self.a.put("answers/%s/%s.json" % (self.host, r["id"]),
                       {"id": r["id"], "action": "done", "made": time.time()})
            self.a.remind("answers")
            self.assertEqual({}, self.a.lists()[0], add)

    def test_done_on_the_phone_never_shows_here(self):
        r = self.a.add("Tea")
        self.a.sleep_past(r["id"])
        self.rounds()
        path = self.answer(r["id"], "done")
        self.a.fire(r["id"])
        self.assertEqual(({}, {}), self.a.lists())
        self.assertEqual([], self.a.came())
        self.a.only()
        self.assertNotIn(path, self.hub.live("remind"), "done, so its answer goes")
        self.a.remind("reopen", r["id"])
        self.assertEqual({r["id"]}, set(self.a.lists()[0]), "undone as any Done")

    def test_later_on_the_phone_comes_again_from_the_hub_and_then_waits_here(self):
        r = self.a.add("Tea")
        self.a.sleep_past(r["id"])
        self.rounds()
        at = int(time.time()) + 900
        self.answer(r["id"], "later", at)
        self.rounds()
        self.assertEqual(1, len(self.relay.sent))
        self.now = at + 61
        self.rounds()
        self.assertEqual(2, len(self.relay.sent), "the computer sleeps past Later's time too")
        self.assertEqual("Tea", self.relay.sent[1][1]["body"])
        self.a.fire(r["id"])
        open_, waiting = self.a.lists()
        self.assertEqual(({}, at), (open_, waiting[r["id"]]["at_unix"]))
        self.a.only()
        self.rounds()
        self.assertEqual(2, len(self.relay.sent))

    def test_later_here_after_the_press_wins(self):
        at = int(self.now) - 1000
        files = {"waiting/h/x.json": {"id": "x", "at": at + 5000, "message": "Tea"},
                 "answers/h/x.json": {"id": "x", "action": "done", "made": at + 10}}
        self.assertEqual((at + 5000, "Tea"), due.next_time(due.by_reminder(files)[("h", "x")]))

    def test_an_open_one_is_done_from_the_phone(self):
        r = self.a.add("Tea")
        self.a.fire(r["id"])
        self.answer(r["id"], "done")
        self.a.only()
        self.assertEqual(({}, {}), self.a.lists())
        with open(os.path.join(self.a.home, "calls")) as f:
            self.assertIn("qs ipc call remind dismiss " + r["id"], f.read())

    def test_an_answer_that_comes_after_the_late_one_was_shown(self):
        """Offline on waking: the late one is shown as it is, and the phone's earlier Done still counts."""
        r = self.a.add("Tea")
        self.a.sleep_past(r["id"])
        made = time.time() - 60
        self.hub.server.shutdown()
        self.hub.server.server_close()
        self.a.fire(r["id"])
        self.assertEqual({r["id"]}, set(self.a.lists()[0]))
        self.a.put("answers/%s/%s.json" % (self.host, r["id"]), {"id": r["id"], "action": "done", "made": made})
        self.a.remind("answers")
        self.assertEqual({}, self.a.lists()[0])

    def test_an_old_or_broken_answer_changes_nothing(self):
        r = self.a.add("Tea")
        for a in ({"action": "done", "made": time.time() - 60}, {"action": "later", "made": time.time() + 9999},
                  {"action": "later", "made": time.time() + 9999, "at": time.time() + 90 * 24 * 3600}, {"made": "x"}, []):
            self.a.put("answers/%s/%s.json" % (self.host, r["id"]), a)
            self.a.remind("answers")
            self.assertEqual({r["id"]}, set(self.a.lists()[1]), a)
            self.assertEqual({}, self.a.folder("answers"))


class PhonePlacesTest(Case):
    """A phone's arrival that couldn't reach the computer (#5790): on the Hub, done at the next sync, then gone."""

    def test_arrived_while_the_computer_was_off(self):
        p = os.path.join(self.a.home, ".config/nightdrive/places.json")
        with open(p, "w") as f:
            json.dump({"places": [{"name": "home", "wifi": ["Den"],
                                   "centre": {"lat": 60.17, "lon": 24.94, "radius": 150}}]}, f)
        now = int(time.time())
        path = "places/%s/phone-1.json" % self.host
        # The phone has the computer's key from before, and signs with it (protocol.md › Places)
        r = subprocess.run([sys.executable, "-I", os.path.join(REPO, "config/hypr/scripts/places"), "phone", "list"], env=self.a.env,
                           capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
        lines = "\n".join(["nightdrive-place-1", "phone-1", "home", "arrive", str(now - 600), str(now - 7200)])
        mac = hmac.new(bytes.fromhex(json.loads(r.stdout)["key"]), lines.encode(), hashlib.sha256).hexdigest()
        body = json.dumps({"device": "phone-1", "places": {
            "home": {"event": "arrive", "made": now - 600, "left": now - 7200, "mac": mac},
            "gone": {"event": "leave", "made": now - 60}}}).encode()
        self.svc.hub.put("remind", path, body, 0, hashlib.sha256(body).hexdigest())
        self.a.only()
        self.assertIn("phone-1", self.a.folder("places"), "synced before the session's bus was up: kept")
        # What the bus gets, as net_signals sends it: a datagram each
        os.makedirs(os.path.join(self.a.env["XDG_RUNTIME_DIR"], "nightdrive"))
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as bus:
            bus.bind(os.path.join(self.a.env["XDG_RUNTIME_DIR"], "nightdrive/emit.sock"))
            bus.settimeout(5)
            self.a.only()
            got = [json.loads(bus.recv(65536)) for _ in range(2)]
        self.assertEqual([(m["t"], m["data"]) for m in got],
                         [("place.arrive", {"place": "home", "by": "phone"}), ("place.phone", {"place": "home", "was": ""})])
        self.assertEqual(now - 600, got[0]["ts"])
        self.assertEqual({}, self.a.folder("places"))
        self.a.only()
        self.assertNotIn(path, self.hub.live("remind"), "done, so it goes")


if __name__ == "__main__":
    unittest.main()
