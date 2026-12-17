#!/usr/bin/env python3
"""Access's and the allowed-for-good files under many writers (#4734): every Claude session's MCP server, the Access
window, the launcher, Welcome and the CLI read, change and write back the whole file. Two at once mustn't lose either
change (filelock); a change over a file that couldn't be read as written keeps a copy of it (.broken); the title's
count of own choices is the rows' dots; and what access.load makes of a file it can't use as written is the safe side
(docs: Settings › Claude › Access). Runs against files of its own."""

import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import access  # noqa: E402
import allowed  # noqa: E402
import filelock  # noqa: E402

# Fork, so the children get the slowed load below (3.14 starts them with forkserver by default)
FORK = multiprocessing.get_context("fork")
# What each read takes in the children: long enough that, unlocked, every writer reads before any writes
SLOW = 0.2
WRITERS = 8
AREAS = ["mail", "notes", "calendar", "tasks", "contacts", "deck", "ferry", "inbox"]


def slowed(load):
    def slow(*args, **kw):
        found = load(*args, **kw)
        time.sleep(SLOW)
        return found
    return slow


def all_at_once(targets):
    procs = [FORK.Process(target=f, args=a) for f, a in targets]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
    return [p.exitcode for p in procs]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.file, self.allowed = root / "claude-access.json", root / "claude-allowed.json"
        self.patches = [mock.patch.object(access, "FILE", self.file),
                        mock.patch.object(access, "INSTALL_STATE", root / "mcp-install.json"),
                        mock.patch.object(allowed, "FILE", self.allowed)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def written(self):
        return json.loads(self.file.read_text())

    def put(self, data):
        self.file.write_text(data if isinstance(data, str) else json.dumps(data))


class Together(Base):
    """Writers at the same moment, each read slowed so that without the lock all of them would read the same file"""

    def test_no_access_change_is_lost(self):
        access.set_level("normal", self.file)
        with mock.patch.object(access, "load", slowed(access.load)):
            codes = all_at_once([(access.set_value, (a, "read", "no", self.file)) for a in AREAS])
        self.assertEqual(codes, [0] * WRITERS)
        self.assertEqual(self.written()["areas"], {a: {"read": "no"} for a in AREAS})

    def test_a_level_and_a_choice_come_one_after_the_other(self):
        access.set_level("normal", self.file)
        with mock.patch.object(access, "load", slowed(access.load)):
            all_at_once([(access.set_option, ("screen", "apps", "add", "kitty", self.file)),
                         (access.set_value, ("mail", "read", "no", self.file))])
        data = self.written()
        self.assertEqual((data["areas"], data["options"]), ({"mail": {"read": "no"}}, {"screen": {"apps": ["kitty"]}}))

    def test_no_key_remembered_or_forgotten_is_lost(self):
        allowed.save({"calendar_add": ["Old"], "open_address": ["a.example"]}, self.allowed)
        with mock.patch.object(allowed, "load", slowed(allowed.load)):
            jobs = [(allowed.remember, ("calendar_add", f"Cal {i}", self.allowed)) for i in range(WRITERS - 1)]
            codes = all_at_once(jobs + [(allowed.forget, ("open_address", None, self.allowed))])
        self.assertEqual(codes, [0] * WRITERS)
        # the forgotten one doesn't come back with a remember that read before it
        self.assertEqual(allowed.load(self.allowed),
                         {"calendar_add": sorted(["Old"] + [f"Cal {i}" for i in range(WRITERS - 1)])})

    def test_without_the_lock_this_does_lose_one(self):
        # The test above can tell: unlocked, the same writers lose changes
        access.set_level("normal", self.file)
        with mock.patch.object(access, "load", slowed(access.load)), \
                mock.patch.object(filelock, "held", lambda path: nullcontext()):
            all_at_once([(access.set_value, (a, "read", "no", self.file)) for a in AREAS])
        self.assertLess(len(self.written().get("areas", {})), WRITERS)

    def test_a_stuck_writer_fails_the_next_with_why(self):
        # One that holds the lock too long (a CLI stopped mid-write) doesn't hang the others: they fail, saying so
        access.set_level("normal", self.file)
        # (flock: another open of the lock file conflicts even in this process)
        with filelock.held(self.file), mock.patch.object(filelock, "WAIT", 0.2):
            with self.assertRaises(OSError) as caught:
                access.set_value("mail", "read", "no", self.file)
            self.assertIn("held by another writer", str(caught.exception))
        self.assertNotIn("areas", self.written())

    def test_the_lock_is_beside_the_file(self):
        access.set_level("open", self.file)
        lock = filelock.lock_path(self.file)
        self.assertEqual(lock.name, ".claude-access.json.lock")
        self.assertEqual(oct(lock.stat().st_mode & 0o777), oct(0o600))


class Broken(Base):
    """A change over a file that couldn't be read as written keeps it as .broken: what the user wrote isn't lost"""

    def copy(self):
        return self.file.with_name(self.file.name + ".broken")

    def test_a_typo_is_kept(self):
        typo = '{"version": 2, "level": "open", "areas": {"mail": {"modify": "no"}, "notes": {"delete": "no"},}}'
        self.put(typo)
        kept = access.set_value("notes", "read", "ask", self.file)
        self.assertEqual(kept, self.copy())
        self.assertEqual(self.copy().read_text(), typo)
        self.assertEqual(self.written()["level"], "strict")   # read as Strict, written as what was read

    def test_newer_unknown_level_and_bad_values_are_kept(self):
        for data in ({"version": 3, "level": "open"}, {"version": 2, "level": "wide"},
                     {"version": 2, "level": "open", "areas": {"mail": {"read": "maybe"}}}):
            with self.subTest(data=data):
                self.put(data)
                kept = access.set_level("normal", self.file)
                self.assertEqual(json.loads(kept.read_text()), data)
                self.assertEqual(self.written(), {"version": 2, "level": "normal"})

    def test_an_earlier_copy_is_kept_too(self):
        self.put("{")
        access.set_level("normal", self.file)
        self.put("{,")
        second = access.set_level("normal", self.file)
        self.assertEqual(self.copy().read_text(), "{")
        self.assertEqual(second.read_text(), "{,")

    def test_a_good_file_isnt_copied(self):
        access.set_level("open", self.file)
        self.assertIsNone(access.set_value("mail", "read", "no", self.file))
        self.assertFalse(self.copy().exists())

    def test_the_cli_says_where_it_is(self):
        home = Path(self.tmp.name) / "home"
        (home / ".config/nightdrive").mkdir(parents=True)
        (home / ".config/nightdrive/claude-access.json").write_text("{")
        env = {k: v for k, v in os.environ.items() if k not in ("NIGHTDRIVE_MCP_HUB",)}
        out = subprocess.run([sys.executable, "-I", str(HERE / "access.py"), "set", "mail", "read", "no"],
                             capture_output=True, text=True, env=dict(env, HOME=str(home)), timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("claude-access.json.broken", out.stderr)
        self.assertEqual((home / ".config/nightdrive/claude-access.json.broken").read_text(), "{")


def tool(area, right, cls):
    return SimpleNamespace(area=area, right=right, cls=cls, name=f"{area}_{right}_{cls}", spec={})


class Count(Base):
    """The title's count of own choices is the rows' dots: an Ask where every tool asks anyway shows as the level's
    and has none, nor has a value where no tool is"""

    def summary(self, tools):
        return access.load(self.file).summary(tools)

    def test_ask_where_every_tool_asks_has_no_dot_and_isnt_counted(self):
        tools = [tool("printing", "modify", "act")]
        access.set_level("normal", self.file)
        access.set_value("printing", "modify", "no", self.file)
        self.assertEqual(self.summary(tools)["own"], 1)
        access.set_value("printing", "modify", "ask", self.file)   # No → Ask
        summary = self.summary(tools)
        rights = {r["id"]: r["rights"] for r in summary["areas"]}
        self.assertFalse(rights["printing"]["modify"]["own"])
        self.assertEqual((summary["own"], summary["custom"]), (0, False))
        # kept as the user's Ask: a tool that doesn't ask, added to the right later, asks too
        self.assertEqual(self.written()["areas"], {"printing": {"modify": "ask"}})
        later = tools + [tool("printing", "modify", "change")]
        self.assertEqual(access.load(self.file).decide("change", "printing", "modify"), "ask")
        self.assertEqual(self.summary(later)["own"], 1)

    def test_a_value_without_tools_isnt_counted(self):
        self.put({"version": 2, "level": "normal", "areas": {"mail": {"read": "no", "modify": "no"}},
                  "options": {"home-assistant": {"unlock": True}}})
        self.assertEqual(self.summary([tool("mail", "read", "read")])["own"], 1)   # Mail's Read: the one with a row
        self.assertEqual(self.summary([])["own"], 0)

    def test_a_level_keeps_what_hides(self):
        # #4736: a new level put the blocked senders back to its empty list, and Claude read that mail again
        access.set_level("normal", self.file)
        access.set_option("mail", "blocked", "add", "bank.example", self.file)
        access.set_option("notifications", "apps", "add", "Signal", self.file)
        access.set_option("screen", "apps", "add", "kitty", self.file)
        access.set_value("mail", "read", "no", self.file)
        summary = self.summary([tool(a, "read", "read") for a in ("mail", "notifications", "screen")])
        # what hides has no part in Custom: a new level keeps it
        self.assertEqual((summary["own"], summary["kept"]), (2, 2))
        access.set_level("open", self.file)
        now = access.load(self.file)
        self.assertEqual(now.option("mail", "blocked"), ["bank.example"])
        # with what the level hides besides, as the safe side
        apps = now.option("notifications", "apps")
        self.assertIn("Signal", apps)
        self.assertLessEqual(set(access.option_default("open", "notifications", "apps")), set(apps))
        self.assertEqual(now.option("screen", "apps"), [])   # what doesn't hide goes back to the level's
        self.assertEqual(now.value("mail", "read"), access.preset("open", "mail", "read"))
        # and the level is the level again, not Custom, so it can be picked
        self.assertEqual(now.summary([tool("mail", "read", "read")])["own"], 0)

    def test_a_level_keeps_read_closed_over_a_list_not_read_whole(self):
        self.put({"version": 2, "level": "normal", "options": {"mail": {"blocked": ["ok.example", "bad\u0001"]}}})
        self.assertEqual(access.load(self.file).value("mail", "read"), "no")
        access.set_level("open", self.file)
        now = access.load(self.file)
        self.assertEqual((now.option("mail", "blocked"), now.value("mail", "read")), (["ok.example"], "no"))


class Load(Base):
    """What access.load makes of a file it can't use as written: Strict, No, or Read closed, never more"""

    def load(self, data):
        self.put(data)
        return access.load(self.file)

    def test_not_json_unknown_level_newer_version_are_strict(self):
        for data, why in (("{", "can't be read"), ("[1]", "isn't a JSON object"),
                          ({"version": 2, "level": "wide"}, "unknown level"),
                          ({"version": 9, "level": "open", "areas": {"mail": {"read": "allow"}}}, "is newer")):
            with self.subTest(data=data):
                now = self.load(data)
                self.assertEqual((now.level, now.own), ("strict", {}))
                self.assertIn(why, now.problem)

    def test_v1_is_read_as_v2(self):
        now = self.load({"level": "open", "areas": {"mail": "off", "notes": "read", "tasks": "change",
                                                     "apps-files": "off", "deck": "loud"}})
        self.assertEqual(now.level, "open")
        self.assertEqual(now.own["mail"], {r: "no" for r in access.RIGHTS})
        self.assertEqual(now.own["notes"], {"modify": "no", "delete": "no"})
        self.assertNotIn("tasks", now.own)
        self.assertEqual(now.own["deck"], {r: "no" for r in access.RIGHTS})   # unknown: closed
        self.assertEqual(now.own["screen"], {"read": "no"})                    # the picture went with Apps and files
        self.assertIn("deck", now.problem)

    def test_a_bad_value_is_no(self):
        now = self.load({"version": 2, "level": "open", "areas": {"mail": {"read": "maybe", "modify": "allow"}}})
        self.assertEqual(now.own["mail"], {"read": "no", "modify": "allow"})
        self.assertEqual(now.value("mail", "read"), "no")
        self.assertIn("mail.read", now.problem)

    def test_an_area_that_isnt_an_object_is_closed(self):
        now = self.load({"version": 2, "level": "open", "areas": {"mail": "allow"}})
        self.assertEqual({r: now.value("mail", r) for r in access.RIGHTS}, {r: "no" for r in access.RIGHTS})

    def test_a_broken_hiding_list_closes_read(self):
        for blocked in (["bank.fi", 3], "bank.fi"):
            with self.subTest(blocked=blocked):
                now = self.load({"version": 2, "level": "open", "options": {"mail": {"blocked": blocked}}})
                self.assertEqual(now.value("mail", "read"), "no")
                self.assertIn("mail.blocked", now.problem)
        now = self.load({"version": 2, "level": "open", "options": {"mail": ["bank.fi"]}})
        self.assertEqual(now.value("mail", "read"), "no")

    def test_a_bad_option_is_off(self):
        now = self.load({"version": 2, "level": "open", "options": {"home-assistant": {"unlock": "yes"}}})
        self.assertIs(now.option("home-assistant", "unlock"), False)


if __name__ == "__main__":
    unittest.main()
