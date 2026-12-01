#!/usr/bin/env python3
"""Mail watches as rules (#3735, #3763): `python3 plugins/mail/lib/watch_test.py`. A throwaway notmuch database and
rules file, the mail.new sender's signals caught, and the rule runner's (actions.run_job) claim run here with the
message to Claude recorded: what wakes a watch and what doesn't, once only, its time-out, the lock, cancel and restore,
and the old watches moved in. On a bus of its own: watch_bus_test.py."""

import email.utils
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import signal_emit  # noqa: E402
import watch  # noqa: E402
import watch_migrate  # noqa: E402
import watch_rules  # noqa: E402
from watch_rules import rules_store  # noqa: E402
import actions  # noqa: E402  config/signals, through watch_rules
import rules_match  # noqa: E402

sys.path.insert(0, str(watch.SCRIPTS))
import schedule_claude  # noqa: E402

# `nightdrive schedule`'s dry runs, as they answer: the session and the time a watch is given
FAKE = r"""#!/usr/bin/env python3
import json, sys, time
args = sys.argv[2:]
to = args[args.index("--to") + 1] if "--to" in args else None
if to == "nobody":
    print("No session named nobody (nightdrive sessions)", file=sys.stderr)
    sys.exit(2)
at = int(args[0][1:]) if args[0].startswith("@") else int(time.time()) + 7200
print(json.dumps({"id": None, "to": to, "at_unix": at}))
"""
SESSION = "11111111-2222-3333-4444-555555555555"


def mail(mid, subject, sender="Maija <maija@b.c>", reply_to=None, date=None):
    extra = f"In-Reply-To: <{reply_to}>\n" if reply_to else ""
    date = email.utils.formatdate(date or time.time(), localtime=True)
    return f"From: {sender}\nTo: Me <me@x.y>\nSubject: {subject}\nMessage-ID: <{mid}>\n{extra}Date: {date}\n\nHi\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="nightmail-watch-"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.root = self.dir / "mail"
        for sub in ("cur", "new", "tmp"):
            (self.root / "acc" / "INBOX" / sub).mkdir(parents=True)
        (self.dir / "notmuch").write_text(f"[database]\npath={self.root}\n[new]\ntags=inbox;unread;\n"
                                          "[search]\nexclude_tags=deleted;spam;\n")
        fake = self.dir / "nightdrive"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        self.lock = self.dir / "locked"
        state = self.dir / ".local/state/nightdrive"
        env = {"NOTMUCH_CONFIG": str(self.dir / "notmuch"), "HOME": str(self.dir), "XDG_RUNTIME_DIR": str(self.dir),
               "CLAUDE_CODE_SESSION_ID": SESSION, "NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_RULES_NOTIFY": "true",
               "NIGHTDRIVE_MCP_OPTIONS": json.dumps({"blocked": ["bank.fi"]}), "NIGHTDRIVE_RULES_LOCK": str(self.lock)}
        self.signals, self.told = [], []
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(watch, "NIGHTDRIVE", fake),
                  mock.patch.object(signal_emit, "STATE", str(state / "mail-signals.json")),
                  mock.patch.object(signal_emit, "accounts", lambda: {"acc": "Work"}),
                  mock.patch.object(signal_emit, "send", lambda t, d, key=None: self.signals.append(d) or True),
                  mock.patch.object(actions, "UNLOCK_POLL", 0.02),
                  mock.patch.object(actions, "run_argv", self.run_argv),
                  mock.patch.object(schedule_claude, "deliver", lambda to, text: self.told.append((to, text)) or
                                    (0, "typed in"))):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("NOTMUCH_PROFILE", None)
        self.n = 0
        self.deliver(mail("m1@b.c", "Offer"))
        self.deliver(mail("o1@b.c", "Other"))
        signal_emit.new()       # the sender's first run: what is there is its baseline

    def run_argv(self, a, msg, rule=None):
        """The runner's run action, here: watch.py fire with what the runner hands it."""
        env = {"NIGHTDRIVE_SIGNAL": json.dumps(msg), "NIGHTDRIVE_RULE": json.dumps(rule)}
        with mock.patch.dict(os.environ, env):
            self.assertEqual(a["argv"][:2], ["python3", str(watch_rules.WATCH)])
            if watch.main(a["argv"][2:]):
                raise RuntimeError("fire failed")

    def deliver(self, text):
        self.n += 1
        (self.root / "acc" / "INBOX" / "new" / f"{self.n}.msg").write_text(text)
        subprocess.run(["notmuch", "new", "--quiet"], check=True, env=os.environ)

    def fetch(self):
        """The hook's mail.new → the rules they fire, run as the bus would (each claimed by the runner)."""
        self.signals.clear()
        signal_emit.new()
        for d in list(self.signals):
            msg = watch_rules.signal(d)
            for r in rules_match.Index(rules_store.read()).fired(msg, lambda *a: None):
                actions.run_job(r, msg, "fired")
        return self.signals

    def thread(self, mid):
        return watch.notmuch("search", "--output=threads", f"id:{mid}").strip()

    def rule(self, wid):
        return next((r for r in rules_store.read() if r["id"] == watch_rules.rule_id(wid)), None)


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class Watches(Base):
    def test_a_reply_in_the_thread_wakes_this_session_once(self):
        w = watch.add(self.thread("m1@b.c"), "Answer the offer")
        self.assertEqual(w["to"], SESSION)
        self.assertEqual(rules_store.problems(self.rule(w["id"])), [])
        self.fetch()
        self.deliver(mail("o2@b.c", "Unrelated"))
        self.assertNotIn("watches", self.fetch()[0])
        self.assertEqual(self.told, [])
        stale = self.rule(w["id"])
        self.deliver(mail("m2@b.c", "Re: Offer", reply_to="m1@b.c"))
        self.assertEqual(self.fetch()[0]["watches"], [w["rule"]])
        self.assertEqual(len(self.told), 1)
        to, text = self.told[0]
        self.assertEqual(to, SESSION)
        self.assertIn("id:m2@b.c", text)
        self.assertIn("From: Maija <maija@b.c>", text)
        self.assertTrue(text.endswith("Answer the offer"))
        self.assertIsNone(self.rule(w["id"]), "a fired watch stayed")
        # A second firing of the same rule (another signal, the bus restarted) finds it claimed
        actions.run_job(stale, watch_rules.signal({"id": "m3@b.c"}), "fired")
        self.deliver(mail("m3@b.c", "Re: Offer", reply_to="m1@b.c"))
        self.assertNotIn("watches", self.fetch()[0])
        self.assertEqual(len(self.told), 1, "a watch woke twice")

    def test_your_own_mail_a_draft_and_blocked_mail_dont_wake(self):
        watch.add("subject:Offer", "Go on", to="Nightdrive Project Manager")
        self.deliver(mail("s1@x.y", "Re: Offer", sender="Me <me@x.y>"))
        watch.notmuch("tag", "+sent", "-inbox", "--", "id:s1@x.y")
        self.deliver(mail("d1@x.y", "Offer draft"))
        watch.notmuch("tag", "+draft", "--", "id:d1@x.y")
        self.deliver(mail("b1@bank.fi", "Offer", sender="Bank <info@bank.fi>"))
        self.fetch()
        # Retagging old mail changes its lastmod: still not new
        watch.notmuch("tag", "+flagged", "--", "id:m1@b.c")
        self.fetch()
        self.assertEqual(self.told, [])
        self.deliver(mail("x1@c.d", "Offer accepted", sender="Liisa <liisa@c.d>"))
        self.fetch()
        self.assertEqual(self.told[0][0], "Nightdrive Project Manager")
        self.assertIn("Liisa", self.told[0][1])

    def test_time_out_once_and_never_beside_the_wake(self):
        w = watch.add("from:liisa@c.d", "Wake anyway", timeout="2h")
        r = self.rule(w["id"])
        self.assertTrue(r["expires"] > time.time() + 7000 and r["on_expire"])
        actions.run_job(r, {}, "expired")
        self.assertEqual(len(self.told), 1)
        self.assertIn("time-out", self.told[0][1])
        self.assertTrue(self.told[0][1].endswith("Wake anyway"))
        actions.run_job(r, {}, "expired")
        actions.run_job(r, watch_rules.signal({"id": "x"}), "fired")
        self.deliver(mail("x1@c.d", "Hi", sender="Liisa <liisa@c.d>"))
        self.fetch()
        self.assertEqual(len(self.told), 1, "the time-out came twice, or the mail woke it after")
        self.assertEqual(watch.main(["show", w["id"], "--json"]), 1)

    def test_under_the_lock_it_waits_marked_and_wakes_once_unlocked(self):
        w = watch.add("from:liisa@c.d", "Go on", timeout="2h")
        self.lock.touch()
        self.deliver(mail("x1@c.d", "Hi", sender="Liisa <liisa@c.d>"))
        t = threading.Thread(target=self.fetch)
        t.start()
        for _ in range(200):
            r = self.rule(w["id"])
            if r and r["row"].get("state") == "unlock":
                break
            time.sleep(0.02)
        self.assertEqual(watch.public(watch.find(w["id"]))["waiting_unlock"], True)
        self.assertEqual(watch_rules.rules(), [], "a watch waiting for the unlock is matched again")
        # Its time-out comes meanwhile: it waits too, and only one of the two acts
        t2 = threading.Thread(target=actions.run_job, args=(r, {}, "expired"))
        t2.start()
        time.sleep(0.1)
        self.lock.unlink()
        t.join(5)
        t2.join(5)
        self.assertEqual(len(self.told), 1)
        self.assertIsNone(self.rule(w["id"]))

    def test_cancel_and_restore(self):
        w = watch.add("from:liisa@c.d", "Go on", timeout="90m")
        self.assertEqual(watch.cancel(w["id"])["id"], w["id"])
        self.assertIsNone(self.rule(w["id"]))
        self.deliver(mail("x1@c.d", "Hi", sender="Liisa <liisa@c.d>"))
        self.fetch()
        self.assertEqual(self.told, [])
        back = watch.restore(w["id"])
        self.assertEqual(back["timeout"], w["timeout"])
        self.deliver(mail("x2@c.d", "Again", sender="Liisa <liisa@c.d>"))
        self.fetch()
        self.assertEqual(len(self.told), 1)
        self.assertIn("id:x2@c.d", self.told[0][1])
        # One whose time-out passed while it was away can't come back
        w = watch.add("from:pekka@c.d", "Later", timeout="2h")
        watch.cancel(w["id"])
        with rules_store.locked(rules_store.removed_path()) as kept:
            kept[-1]["expires"] = time.time() - 1
        with self.assertRaisesRegex(ValueError, "time-out has passed"):
            watch.restore(w["id"])

    def test_refusals(self):
        with self.assertRaises(ValueError):
            watch.add("from:a", "")
        with self.assertRaises(ValueError):
            watch.add("from:a", "x", to="nobody")
        with self.assertRaises(ValueError):
            watch.add("from:a", "x" * (watch.PROMPT_MAX + 1))
        with self.assertRaises(ValueError):
            watch.cancel("deadbeef")
        with self.assertRaises(ValueError):
            watch.fire("deadbeef")      # only the runner's, with the rule it claimed
        self.assertEqual(rules_store.read(), [])

    def test_no_watches_no_notmuch(self):
        self.assertEqual(watch_rules.matching(["a@b.c"], notmuch=mock.Mock(side_effect=AssertionError)), {})
        self.assertEqual(watch_rules.matching([], waiting=[{"row": {}}], notmuch=mock.Mock(side_effect=AssertionError)),
                         {})


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class Migration(Base):
    def test_old_watches_move_in_with_their_time_out_and_catch_up(self):
        now = int(time.time())
        rev = int(watch.notmuch("count", "--lastmod", "*").split()[-1]) + 1
        sexp = watch.full_query("from:liisa@c.d")

        def old(wid, deadline, row):
            return {"id": wid, "query": "from:liisa@c.d", "sexp": sexp, "prompt": "Go on " + wid, "to": SESSION,
                    "created": now - 60, "rev": rev, "since": now - 86400, "deadline": deadline,
                    "timeout_row": row, "baseline": []}
        # Its time-out as schedule kept it since #3762: a rule of its own
        with rules_store.locked(rules_store.path()) as rules:
            rules.append({"id": "schedule-t1", "app": "schedule", "row": {"id": "t1", "at": now + 3600}})
        Path(watch_migrate.old_path()).write_text(json.dumps({"watches": [
            old("aaaa1111", now + 3600, "t1"), old("bbbb2222", now - 5, "t2"), old("cccc3333", None, None)]}))
        self.deliver(mail("x1@c.d", "Hi", sender="Liisa <liisa@c.d>"))   # came before the update's first run
        fired, disarmed = [], []
        added = watch_migrate.run(fire=lambda r, d: fired.append((r["id"], d["id"], d["from"])),
                                  disarm=disarmed.append)
        self.assertEqual([r["id"] for r in added], ["mail-aaaa1111", "mail-cccc3333"])
        ids = [r["id"] for r in rules_store.read()]
        self.assertNotIn("schedule-t1", ids, "the old time-out would come twice")
        self.assertEqual(disarmed, ["t1"])
        self.assertEqual(self.rule("aaaa1111")["expires"], now + 3600)
        self.assertNotIn("expires", self.rule("cccc3333"))
        self.assertTrue(all(rules_store.problems(r) == [] for r in added))
        self.assertEqual(sorted(fired), [("mail-aaaa1111", "x1@c.d", "liisa@c.d"),
                                         ("mail-cccc3333", "x1@c.d", "liisa@c.d")])
        self.assertFalse(os.path.exists(watch_migrate.old_path()))
        self.assertTrue(os.path.exists(watch_migrate.old_path() + ".migrated"))
        self.assertEqual(watch_migrate.run(), [])
        self.assertEqual(len(watch.waiting()), 2)


if __name__ == "__main__":
    unittest.main()
