#!/usr/bin/env python3
"""No rule or reminder goes quietly from rules.json (#4686): `.github/ci/check.py --test config/signals/rules_kept_test.py`.

A broken file is kept beside the new one and told of, an unreadable one never written over, an entry without an id
written back; what read() leaves out is in `rules list` and the journal. A reminder of any length and a wait filled with
an empty or a long text still come; a row waits for the unlock past a rule's limit; a removal comes back whole, and
`remove all` takes the user's own only."""
import glob, json, os, subprocess, sys, threading, time, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import actions  # noqa: E402
import rules_rows  # noqa: E402
import rules_store  # noqa: E402
import rules_wait  # noqa: E402
import timer_fire  # noqa: E402
from testbus import Bus  # noqa: E402

RULES_CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/rules"))
REMIND = os.path.realpath(os.path.join(HERE, "../hypr/scripts/remind"))
HI = [{"type": "notify", "title": "Hi"}]
LONG = "x" * (actions.TEXT_MAX + 500)


def until(test, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = test()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("never happened")


def rule(rid, **kw):
    return {"id": rid, "on": "user.x", "do": HI, "created": 1, **kw}


def unless(**kw):
    return rule("sent", **{"on": "mail.sent", "unless": {"on": "mail.new", "within": 1, "if": [
        {"field": "thread", "op": "eq", "value": "{thread}"}]}, **kw})


class Case(unittest.TestCase):
    """A bus (not started) and its home; notify-send writes its arguments to self.told."""

    def setUp(self):
        self.bus = Bus()
        self.addCleanup(self.bus.stop)
        self.notes = os.path.join(self.bus.root, "told")
        fake = os.path.join(self.bus.root, "notify")
        with open(fake, "w") as f:
            f.write(f"#!/usr/bin/python3 -I\nimport json, sys\nopen({self.notes!r}, 'a').write(json.dumps(sys.argv) + '\\n')\n")
        os.chmod(fake, 0o755)
        self.lock = os.path.join(self.bus.root, "locked")
        self.bus.env.update(NIGHTDRIVE_RULES_NOTIFY=fake, NIGHTDRIVE_RULES_LOCK=self.lock, NIGHTDRIVE_RULES_POLL="0.1")
        for p in (mock.patch.dict(os.environ, {k: self.bus.env[k] for k in ("HOME", "XDG_RUNTIME_DIR",
                                                                             "NIGHTDRIVE_RULES_LOCK")}),
                  mock.patch.object(actions, "NOTIFY_SEND", fake), mock.patch.object(actions, "UNLOCK_POLL", 0.05)):
            p.start()
            self.addCleanup(p.stop)
        self.p = rules_store.path()
        os.makedirs(os.path.dirname(self.p))

    def put(self, *rules):
        self.raw(json.dumps({"rules": list(rules)}))

    def raw(self, text):
        with open(self.p, "w") as f:
            f.write(text)

    def ids(self):
        with open(self.p) as f:
            return [r.get("id") for r in json.load(f)["rules"]]

    def told(self):
        """[(title, body)] of the notifications so far."""
        if not os.path.exists(self.notes):
            return []
        with open(self.notes) as f:
            return [tuple(json.loads(line)[-2:]) for line in f if line.endswith("\n")]

    def cli(self, *args, cmd=RULES_CLI):
        return subprocess.run([cmd, *args], env=self.bus.env, capture_output=True, text=True, timeout=20)


class File(Case):
    def test_a_broken_file_is_kept_and_told(self):
        for i, broken in enumerate(('{"rules": [{"id": "r1"},]}', '[{"id": "r1"}]', '{"rules": {"id": "r1"}}', "")):
            with self.subTest(broken):
                for old in glob.glob(self.p + ".broken-*"):
                    os.remove(old)
                self.raw(broken)
                with rules_store.locked(self.p):      # nothing changed: someone may be editing it
                    pass
                self.assertEqual(glob.glob(self.p + ".broken-*"), [])
                p = self.cli("add", "user.x", "--notify", "New")
                self.assertEqual(p.returncode, 0, p.stderr)
                kept = glob.glob(self.p + ".broken-*")
                self.assertEqual(len(kept), 1)
                with open(kept[0]) as f:
                    self.assertEqual(f.read(), broken)
                self.assertIn(kept[0], p.stderr)
                self.assertEqual(len(self.ids()), 1)
                told = until(lambda: self.told()[i:])
                self.assertEqual(told[0][0], "rules.json couldn't be read")
                self.assertIn(kept[0], told[0][1])

    def test_two_broken_in_one_second(self):
        for text in ("{one", "{two"):
            self.raw(text)
            self.assertTrue(rules_store.add(rule(text[1:]))[0])
        self.assertEqual(len(glob.glob(self.p + ".broken-*")), 2)

    def test_an_unreadable_file_is_never_written_over(self):
        self.put(rule("r1"))
        real = open

        def deny(path, *a, **kw):
            if path == self.p:
                raise PermissionError(13, "Permission denied")
            return real(path, *a, **kw)
        with mock.patch("builtins.open", deny):      # not chmod: CI's root reads it anyway
            with self.assertRaises(OSError):
                rules_store.add(rule("r2"))
            why = []
            self.assertEqual(rules_store.read(left_out=why), [])
            self.assertIn("Permission denied", why[0])
        self.assertEqual(self.ids(), ["r1"])

    def test_unreadable_from_the_commands(self):
        os.mkdir(self.p)                              # a directory there: an OSError that isn't "no file"
        for cmd, args in ((RULES_CLI, ("add", "user.x", "--notify", "Hi")), (REMIND, ("wake", "Tea"))):
            p = self.cli(*args, cmd=cmd)
            self.assertEqual(p.returncode, 1)
            self.assertIn("can't be read", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

    def test_an_entry_no_command_can_use_stays(self):
        self.put({"on": "user.x", "do": HI, "label": "by hand"}, rule("r1"),
                 {"id": "remind-a", "app": "remind", "on": "wake", "do": HI, "row": {"id": "a", "message": "no time"}})
        self.assertTrue(rules_store.add(rule("r2"))[0])
        with rules_rows.locked("remind") as rows:
            self.assertEqual(rows, [])
            rows.append({"id": "b", "on": "wake", "message": "Tea"})
        self.assertEqual(set(self.ids()), {None, "r1", "r2", "remind-a", "remind-b"})

    def test_list_and_the_journal_say_what_is_left_out(self):
        self.put(rule("good"), rule("bad", do=[{"type": "beep"}]))
        out = self.cli("list").stdout
        self.assertIn("rule 2 (bad) left out", out)
        self.assertIn(self.p, out)
        doc = json.loads(self.cli("list", "--json").stdout)
        self.assertEqual(([r["id"] for r in doc["rules"]], len(doc["left_out"])), (["good"], 1))
        self.raw("{not json")
        self.assertIn("every rule left out", self.cli("list").stdout)
        self.bus.start()
        self.assertIn("every rule left out", self.bus.down())


class Comes(Case):
    def test_a_long_reminder(self):
        self.put(rules_rows.as_rule("remind", {"id": "aa", "at": int(time.time()) - 1, "message": LONG}))
        with mock.patch.object(actions, "remind") as remind:
            self.assertEqual(timer_fire.fire("remind", "aa")["by"], "here")
        self.assertEqual(remind.call_args[0][0]["text"], LONG)       # whole
        self.assertEqual(self.ids(), [])

    def test_a_rule_as_written_is_still_held_to_the_limit(self):
        for text in (LONG, " "):
            self.assertIsNone(rules_store.add(rule("r", do=[{"type": "remind", "text": text}]))[0])
        self.assertTrue(rules_store.problems(rule("wait-a", app="wait", row={"id": "a"}, expires=2, do=[], on_expire=[
            {"type": "notify", "title": 5}])))        # a row's shape is checked as any other's

    def test_a_wait_with_an_empty_or_long_text(self):
        self.bus.start()
        for subject, title in (("", "No reply"), ("ok", "ok"), (LONG, LONG)):
            with self.subTest(subject[:5]):
                before = len(self.told())
                self.bus.write_rules([unless(label="No reply", do=[
                    {"type": "notify", "title": "{subject}", "body": "{snippet}"}])])
                self.bus.datagram({"t": "mail.sent", "data": {"thread": "t1", "subject": subject}})
                self.assertEqual(until(lambda: self.told()[before:]), [(title, "")])
                until(lambda: self.ids() == ["sent"])

    def test_a_wait_with_an_empty_word_in_a_command(self):
        button = {"label": "Open", "run": ["xdg-open", "{link}"]}
        w = rules_wait.wait_of(unless(do=[{"type": "run", "argv": ["echo", "{subject}"]},
                                          {"type": "notify", "title": "x", "actions": [button]}]),
                               {"t": "mail.sent", "data": {}}, time.time())
        self.assertEqual(rules_store.problems(w), [])

    def test_an_empty_title_without_a_wait(self):
        a = actions.named(actions.filled({"type": "notify", "title": "{subject}"}, {"data": {}}), rule("r"))
        self.assertEqual(a["title"], "user.x")

    def test_a_row_waits_for_the_unlock_past_the_limit(self):
        out = os.path.join(self.bus.root, "fired")
        r = rules_rows.as_rule("remind", {"id": "aa", "at": int(time.time()) - 1, "message": "Tea"})
        self.put({**r, "do": [{"type": "run", "argv": ["touch", out]}]})
        open(self.lock, "w").close()
        with mock.patch.object(actions, "UNLOCK_MAX", 0.1):
            t = threading.Thread(target=timer_fire.fire, args=("remind", "aa"))
            t.start()
            time.sleep(0.6)
            self.assertFalse(os.path.exists(out))
            os.remove(self.lock)
            t.join(10)
            self.assertTrue(os.path.exists(out))
            self.assertEqual(self.ids(), [])
            # A rule's own action gives up then, and says so
            open(self.lock, "w").close()
            actions.run_job(rule("r", do=[{"type": "run", "argv": ["touch", out]}]), {"t": "user.x"})
        self.assertIn("the screen stayed locked", self.told()[-1][1])


class Removed(Case):
    def test_a_rule_with_many_waits_comes_back(self):
        r = unless()
        r["unless"]["within"] = 3600
        self.put(r)
        for i in range(25):
            rules_wait.begin(self.p, r, {"t": "mail.sent", "data": {"thread": str(i)}}, time.time())
        before = set(self.ids())
        rules_store.remove("sent")
        self.assertEqual(self.ids(), [])
        self.assertEqual(rules_store.restore("sent")[1], [])
        self.assertEqual(set(self.ids()), before)
        self.assertEqual(rules_store.removed(), [])

    def test_all_comes_back(self):
        ids = [f"r{i}" for i in range(30)]
        self.put(*map(rule, ids))
        self.assertEqual(len(rules_store.remove("all")), 30)
        for i in ids:
            self.assertEqual(rules_store.restore(i)[1], [])
        self.assertEqual(self.ids(), ids)

    def test_the_last_removals_are_kept(self):
        for i in range(rules_store.KEEP_REMOVED + 3):
            self.put(rule(f"r{i}"))
            rules_store.remove(f"r{i}", now=1000 + i)
        kept = [k["id"] for k in rules_store.removed()]
        self.assertEqual((len(kept), kept[0]), (rules_store.KEEP_REMOVED, "r3"))

    def test_all_is_the_users_own(self):
        remind = rules_rows.as_rule("remind", {"id": "abc", "on": "wake", "message": "Tea"})
        mine = unless()
        wait, orphan = (rules_wait.wait_of(x, {"t": "mail.sent", "data": {"thread": "1"}}, time.time() + 3600)
                        for x in (mine, unless(id="gone")))
        self.put(mine, remind, rule("quick-1"), wait, orphan)
        p = self.cli("remove", "all")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.ids(), ["remind-abc", "quick-1"])
        self.assertIn("Left: remind-abc, quick-1", p.stdout)
        self.assertIn("Removed " + orphan["id"], p.stdout)
        self.assertNotIn(wait["id"], p.stdout)                      # its rule's: it comes back with it
        p = self.cli("remove", "all")
        self.assertEqual(p.returncode, 1)
        self.assertIn("remind-abc", p.stderr)

    def test_a_failed_write_loses_nothing(self):
        self.put(rule("r1"))
        os.mkdir(rules_store.removed_path())                        # the removed ones' file can't be read
        with self.assertRaises(OSError):
            rules_store.remove("r1")
        self.assertEqual(self.ids(), ["r1"])


if __name__ == "__main__":
    unittest.main()
