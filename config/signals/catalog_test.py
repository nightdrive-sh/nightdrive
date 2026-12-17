#!/usr/bin/env python3
"""The signal catalogue (#3751): `python3 config/signals/catalog_test.py`. The core's own (core.json) is sound and
covers the plan's first signals; an entry's mistakes are each told; a plugin's file joins it, a broken one is left out
without hiding the rest, and a name taken twice keeps the first; families (user.*) count as known."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import catalog  # noqa: E402

GOOD = {"name": "localsend.received", "kind": "event", "area": "apps-files", "summary": "A file came."}


class CatalogTest(unittest.TestCase):
    def test_core_is_sound(self):
        entries, problems = catalog.load(external="/nonexistent")
        self.assertEqual(problems, [])
        names = {e["name"] for e in entries}
        for n in ("sleep.request", "sleep.before", "wake", "mail.new", "session.waiting", "download.done",
                  "power.ac", "place.current", "user.*"):
            self.assertIn(n, names)
        # The repo's plugins describe their own (Mail's mail.*, #3756)
        owner = {e["name"]: e["owner"] for e in entries}
        self.assertEqual({owner[n] for n in ("mail.new", "mail.sent", "mail.sync.failed")}, {"mail"})
        self.assertEqual(owner["sleep.request"], "core")

    def test_entry_problems(self):
        areas = catalog.areas()
        self.assertEqual(catalog.check_entry(GOOD, areas), [])
        bad = catalog.check_entry({"name": "Bad", "kind": "x", "area": "nope", "extra": 1, "data": [1]}, areas)
        for text in ("unknown key 'extra'", "no summary", "name 'Bad'", "kind 'x'", "area 'nope'", "data:"):
            self.assertTrue(any(text in p for p in bad), (text, bad))
        req = catalog.check_entry({**GOOD, "kind": "request"}, areas)
        self.assertTrue(any(".request" in p for p in req))

    def test_plugins_join(self):
        with tempfile.TemporaryDirectory() as repo:
            os.makedirs(os.path.join(repo, "config/signals"))
            for pid, doc in (("good", {"signals": [GOOD, {**GOOD, "name": "mail.new"}]}),
                             ("broken", "{not json"),
                             ("half", {"signals": [{**GOOD, "name": "half.ok"}, {**GOOD, "name": "Half.Bad"}]})):
                os.makedirs(os.path.join(repo, "plugins", pid))
                with open(os.path.join(repo, "plugins", pid, "signals.json"), "w") as f:
                    f.write(doc if isinstance(doc, str) else json.dumps(doc))
            with open(os.path.join(repo, "config/signals/core.json"), "w") as f:
                json.dump({"signals": [{**GOOD, "name": "mail.new", "area": "mail"}]}, f)
            entries, problems = catalog.load(repo=repo, external="/nonexistent")
        self.assertEqual([(e["name"], e["owner"]) for e in entries],
                         [("half.ok", "half"), ("localsend.received", "good"), ("mail.new", "core")])
        self.assertTrue(any("broken" in p and "doesn't parse" in p for p in problems))
        self.assertTrue(any("also in core" in p for p in problems))
        self.assertTrue(any("Half.Bad" in p for p in problems))

    def test_an_external_plugin_joins_once_installed(self):
        """One only added (plugins add marks it new) runs nothing yet, and a signal's sent_on is a command (#4689)."""
        with tempfile.TemporaryDirectory() as d:
            repo, ext, fresh = (os.path.join(d, x) for x in ("repo", "ext", "fresh"))
            os.makedirs(os.path.join(repo, "config/signals"))
            for pid in ("kept", "new"):
                os.makedirs(os.path.join(ext, pid))
                open(os.path.join(ext, pid, "signals.json"), "w").close()
            os.makedirs(fresh)
            open(os.path.join(fresh, "new"), "w").close()
            self.assertEqual([o for _, o in catalog.files(repo, ext, fresh)], ["kept"])
            os.remove(os.path.join(fresh, "new"))      # plugins install
            self.assertEqual([o for _, o in catalog.files(repo, ext, fresh)], ["kept", "new"])

    def test_an_off_plugin_keeps_its_signals_but_acts_on_none(self):
        """Rules may name an off plugin's signals, but the bus runs none of its commands nor shows its notifications."""
        entry = {**GOOD, "name": "quiet.ping", "area": "quiet", "sent_on": {"on": "day.first_unlock", "run": ["quiet"]},
                 "notify": {"title": "Ping"}}
        with tempfile.TemporaryDirectory() as d:
            repo, ext, fresh, off = (os.path.join(d, x) for x in ("repo", "ext", "fresh", "off"))
            os.makedirs(os.path.join(repo, "config/signals"))
            os.makedirs(os.path.join(ext, "quiet"))
            with open(os.path.join(ext, "quiet", "signals.json"), "w") as f:
                json.dump({"signals": [entry]}, f)
            os.makedirs(off)
            open(os.path.join(off, "quiet"), "w").close()        # plugins off quiet
            entries, problems = catalog.load(repo, ext, fresh, off)
            self.assertEqual(problems, [])
            self.assertEqual([e["name"] for e in entries], ["quiet.ping"])
            self.assertNotIn("sent_on", entries[0])
            self.assertNotIn("notify", entries[0])
            os.remove(os.path.join(off, "quiet"))                # plugins on quiet
            entries, _ = catalog.load(repo, ext, fresh, off)
            self.assertEqual(entries[0]["sent_on"], entry["sent_on"])
            self.assertEqual(entries[0]["notify"], entry["notify"])

    def test_known(self):
        known = catalog.known_matcher([{"name": "mail.new"}, {"name": "user.*"}])
        self.assertTrue(known("mail.new") and known("user.anything.else"))
        self.assertFalse(known("mail.old") or known("users.x"))


    def test_key_coalesce_and_field_areas(self):
        areas = catalog.areas()
        state = {**GOOD, "name": "window.focused", "kind": "state", "coalesce_ms": 300, "key": "app",
                 "data": {"app": "its class", "title": {"desc": "the window's title", "area": "screen"}}}
        self.assertEqual(catalog.check_entry(state, areas), [])
        for change, text in (({"coalesce_ms": -1}, "coalesce_ms"), ({"coalesce_ms": True}, "coalesce_ms"),
                             ({"kind": "event"}, "only a state's"), ({"key": "nope"}, "key:"),
                             ({"data": {"t": {"desc": "x", "area": "nope"}}}, "data:"),
                             ({"data": {"t": {"area": "screen"}}}, "data:")):
            got = catalog.check_entry({**state, **change}, areas)
            self.assertTrue(any(text in p for p in got), (change, got))
        self.assertEqual(catalog.describe(state["data"]["title"]), "the window's title")

    def test_visible(self):
        index = catalog.Index([
            {"name": "window.focused", "area": "apps-files",
             "data": {"app": "x", "title": {"desc": "x", "area": "screen"}}},
            {"name": "mail.new", "area": "mail", "data": {"from": "x"}},
            {"name": "user.*", "area": "signals", "data": {}}])
        msg = {"t": "window.focused", "data": {"app": "firefox", "title": "Bank"}}
        self.assertEqual(catalog.visible(msg, {"apps-files"}, index)["data"], {"app": "firefox"})
        self.assertIs(catalog.visible(msg, {"apps-files", "screen"}, index), msg)
        self.assertEqual(msg["data"]["title"], "Bank")           # the original stays whole
        self.assertIsNone(catalog.visible({"t": "mail.new", "data": {}}, {"apps-files"}, index))
        self.assertIsNotNone(catalog.visible({"t": "user.x.y", "data": {}}, {"signals"}, index))
        self.assertIsNone(catalog.visible({"t": "nobody.knows", "data": {}}, {"mail"}, index))

    def test_hide_unless(self):
        """A Home Assistant signal that tells whether anyone is home reaches Claude only with Access's presence (#3775)"""
        e = {**GOOD, "name": "home_assistant.state", "kind": "state", "area": "home-assistant",
             "data": {"entity": "x", "presence": "x"}, "hide_unless": {"field": "presence", "option": "presence"}}
        self.assertEqual(catalog.check_entry(e, catalog.areas()), [])
        for bad in ({"field": "nope", "option": "presence"}, {"field": "presence", "option": "nope"}, "presence"):
            self.assertTrue(any("hide_unless" in p for p in catalog.check_entry({**e, "hide_unless": bad},
                                                                                catalog.areas())), bad)
        index = catalog.Index([e])
        home = {"t": "home_assistant.state", "data": {"entity": "person.matti", "presence": True}}
        door = {"t": "home_assistant.state", "data": {"entity": "binary_sensor.door", "presence": False}}
        on = lambda area, option: (area, option) == ("home-assistant", "presence")   # noqa: E731
        off = lambda area, option: False   # noqa: E731
        self.assertIsNone(catalog.visible(home, {"home-assistant"}, index, off))
        self.assertIsNone(catalog.visible(home, {"home-assistant"}, index))
        self.assertIs(catalog.visible(home, {"home-assistant"}, index, on), home)
        self.assertIs(catalog.visible(door, {"home-assistant"}, index, off), door)

if __name__ == "__main__":
    unittest.main()
