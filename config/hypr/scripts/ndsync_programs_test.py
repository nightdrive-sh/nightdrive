#!/usr/bin/env python3
"""The programs `nightdrive sync` installs where they are missing (#3361), end to end on two throwaway machines and a
Hub in memory (ndsync_test.py's). What each machine has, and what its installs do, is ndsync_system.Fake's
(NIGHTDRIVE_PROGRAMS_FAKE): nothing is installed for real. What one machine installed (and had before: the seed)
reaches the other's list; the other installs the missing ones, skips what isn't for its architecture and what it
marked not here, says a failure and goes on, and removes nothing a removal elsewhere took off the list.

    .github/ci/check.py --test config/hypr/scripts/ndsync_programs_test.py
"""
import json
import os
import pty
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ndsync_test as base  # noqa: E402
import ndsync_programs as programs  # noqa: E402

A_HAS = {
    "installed": ["plugin:home-assistant", "plugin:mail", "plugin:keyd", "plugin:slack"],
    "plugins": {"home-assistant": {"name": "Home Assistant"}, "mail": {"group": "app", "default": "on"},
                "keyd": {"default": "on"}, "slack": {"group": "webapp"},
                "my_ext": {"external": True, "url": "https://TOKEN@example.com/me/my_ext.git"}},
    # Apostrophe is a Nightdrive plugin's Flatpak (plugins/apostrophe): not the user's own
    "user_flatpaks": ["org.gimp.GIMP", "org.gnome.gitlab.somas.Apostrophe"],
    "webapps": [["clockify", "Clockify", "https://app.clockify.me"], ["slack", "Slack", "https://app.slack.com/client/T0"]],
}
A_HAS["installed"].append("plugin:my_ext")


class ProgramsTest(unittest.TestCase):
    def setUp(self):
        hub = base.testhub.TestHub()
        self.url = hub.url
        self.addCleanup(hub.stop)
        self.a, self.b = base.Machine("a"), base.Machine("b")
        self.addCleanup(self.a.close)
        self.addCleanup(self.b.close)
        self.a.put("theme", base.THEME)
        self.a.machine(A_HAS)
        self.b.machine({"arch": "aarch64", "plugins": {"home-assistant": {"name": "Home Assistant"}, "slack": {}},
                        "unavailable": {"dnf:htop": "not in this machine's repositories (aarch64)"},
                        "fail": {"plugin:home-assistant": "its installer failed (exit 1)"}})
        for m in (self.a, self.b):
            m.run("join", self.url)

    def programs(self, m, *args, code=0):
        return m.nsync("programs", *args, code=code)

    def answer_no(self, *args):
        """b's sync in a terminal, its question answered n: what it printed."""
        main, term = pty.openpty()
        try:
            os.write(main, b"n\n")
            r = subprocess.run([sys.executable, "-I", base.TOOL, *args], env=self.b.env, stdin=term,
                               capture_output=True, text=True, timeout=60)
        finally:
            os.close(term)
            os.close(main)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def listed(self, m):
        return json.loads(self.programs(m, "--json").stdout)["programs"]

    def test_what_one_installed_is_installed_on_the_other(self):
        self.programs(self.a, "add", "dnf", "htop")
        out = self.a.nsync("join", "--name", "a").stdout
        self.assertIn("first machine", out)
        self.assertEqual(sorted(self.a.get("programs")), [
            "dnf:htop", "flatpak:org.gimp.GIMP", "plugin:home-assistant", "plugin:my_ext", "plugin:slack",
            "webapp:clockify"])
        # An external plugin's address goes without its token
        self.assertEqual(self.a.get("programs")["plugin:my_ext"], {"url": "https://example.com/me/my_ext.git"})

        r = json.loads(self.b.nsync("join", "--name", "b", "--json").stdout)
        self.assertEqual([m["key"] for m in r["programs"]["missing"]], [
            "plugin:home-assistant", "plugin:my_ext", "plugin:slack", "dnf:htop", "flatpak:org.gimp.GIMP",
            "webapp:clockify"])
        self.assertEqual(self.b.has().get("installed", []), [])       # no terminal: nothing installed by itself
        with open(os.path.join(self.b.state, "status.json")) as f:
            self.assertEqual(len(json.load(f)["programs"]["missing"]), 6)

        r = self.programs(self.b, "install", "--yes", code=1)
        self.assertIn("Installed: my_ext (Nightdrive), slack (Nightdrive), org.gimp.GIMP (Flatpak), Clockify (web app).",
                      r.stdout)
        self.assertIn("Failed: Home Assistant (Nightdrive): its installer failed (exit 1)", r.stdout)
        self.assertIn("Skipped, not for aarch64: htop (dnf).", r.stdout)
        self.assertEqual(sorted(self.b.has()["installed"]), [
            "flatpak:org.gimp.GIMP", "plugin:my_ext", "plugin:slack", "webapp:clockify"])
        with open(os.path.join(self.b.state, "status.json")) as f:
            pr = json.load(f)["programs"]
        self.assertEqual([m["key"] for m in pr["missing"]], ["plugin:home-assistant"])
        self.assertEqual([m["key"] for m in pr["unavailable"]], ["dnf:htop"])
        # Not offered again by the next sync (Settings › Hub's row): only the failed one is
        r = json.loads(self.b.nsync("--json").stdout)["programs"]
        self.assertEqual([m["key"] for m in r["missing"]], ["plugin:home-assistant"])
        self.assertEqual([m["key"] for m in r["unavailable"]], ["dnf:htop"])
        # Skipped here: off the status at once
        self.programs(self.b, "skip", "plugin", "home-assistant")
        with open(os.path.join(self.b.state, "status.json")) as f:
            self.assertEqual(json.load(f)["programs"]["missing"], [])

    def test_not_here_is_never_installed_here(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.programs(self.b, "skip", "flatpak:org.gimp.GIMP")
        self.programs(self.a, "add", "dnf", "ripgrep")
        self.a.nsync()
        r = json.loads(self.b.nsync("--json").stdout)
        missing = [m["key"] for m in r["programs"]["missing"]]
        self.assertIn("dnf:ripgrep", missing)
        self.assertNotIn("flatpak:org.gimp.GIMP", missing)
        self.assertEqual(r["programs"]["not_here"], ["flatpak:org.gimp.GIMP"])
        state = {p["key"]: p["state"] for p in self.listed(self.b)}
        self.assertEqual(state["flatpak:org.gimp.GIMP"], "not here")
        self.assertEqual(state["dnf:ripgrep"], "missing")
        # It went no further than this machine: a still has it, and a's own install of it is on the list
        self.a.nsync()
        self.assertIn("flatpak:org.gimp.GIMP", self.a.get("programs"))
        # Installed here after all (the launcher's add): on the list for every machine, not skipped here any more
        self.programs(self.b, "add", "flatpak", "org.gimp.GIMP")
        self.assertEqual(programs_here(self.b), {})

    def test_a_removal_elsewhere_removes_nothing_here(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.programs(self.b, "install", "--yes", code=1)
        self.programs(self.a, "removed", "flatpak", "org.gimp.GIMP")
        out = self.a.nsync().stdout
        self.assertIn("programs › org.gimp.GIMP (Flatpak): removed", out)
        r = json.loads(self.b.nsync("--json").stdout)       # Settings › Hub's sync: said there, and kept
        self.assertEqual([m["key"] for m in r["programs"]["removed_here"]], ["flatpak:org.gimp.GIMP"])
        out = self.b.nsync().stdout
        self.assertIn("Removed on another machine, still installed here: org.gimp.GIMP (Flatpak)", out)
        self.assertIn("Removed on another machine, still installed here: org.gimp.GIMP", self.b.nsync("status").stdout)
        self.assertIn("flatpak:org.gimp.GIMP", self.b.has()["installed"])
        self.assertNotIn("flatpak:org.gimp.GIMP", self.b.get("programs"))
        # Settings › Hub's Install… (sync programs install) beside it keeps it
        self.programs(self.b, "install", "--yes", code=None)
        self.assertIn("Removed on another machine", self.b.nsync("status").stdout)
        # Once it is gone here too, it isn't said any more
        has = self.b.has()
        has["installed"].remove("flatpak:org.gimp.GIMP")
        self.b.machine(has)
        self.assertNotIn("Removed on another machine", self.b.nsync().stdout)

    def test_a_removal_in_a_sync_without_programs_is_said_by_the_next(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.programs(self.b, "install", "--yes", code=None)
        self.programs(self.a, "removed", "webapp", "clockify")
        self.a.nsync()
        has = self.b.has()
        has["webapps"] = [["clockify", "Clockify", "https://app.clockify.me"]]      # as a real one is, installed
        self.b.machine(has)
        self.b.nsync("--no-programs")
        self.assertIn("Removed on another machine, still installed here: Clockify (web app)", self.b.nsync().stdout)
        self.assertIn("still installed here: Clockify", self.b.nsync("status").stdout)

    def both_have_gimp(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.programs(self.b, "install", "--yes", code=None)

    def hints(self):
        """What b's status says was removed elsewhere, as Settings › Hub reads it."""
        with open(os.path.join(self.b.state, "status.json")) as f:
            return [r["key"] for r in json.load(f)["programs"]["removed_here"]]

    def test_a_forget_elsewhere_says_nothing_here(self):
        self.both_have_gimp()
        self.programs(self.a, "forget", "flatpak", "org.gimp.GIMP")
        self.assertIn("programs › org.gimp.GIMP (Flatpak): removed", self.a.nsync().stdout)
        self.assertNotIn("Removed on another machine", self.b.nsync().stdout)
        self.assertEqual(self.hints(), [])
        self.assertNotIn("flatpak:org.gimp.GIMP", self.b.get("programs"))
        # Back on the list and then uninstalled: that is said. Its mark shows nowhere as a program
        self.programs(self.a, "add", "flatpak", "org.gimp.GIMP")
        self.a.nsync()
        self.b.nsync()
        self.programs(self.a, "removed", "flatpak", "org.gimp.GIMP")
        self.assertNotIn("removed:", self.a.nsync().stdout)
        self.assertNotIn("removed:", self.b.nsync().stdout)
        self.assertEqual(self.hints(), ["flatpak:org.gimp.GIMP"])
        self.assertNotIn("removed:", self.programs(self.b, "--json").stdout)
        # Forgotten after all: the hint goes with the next sync
        self.programs(self.a, "forget", "flatpak", "org.gimp.GIMP")
        self.a.nsync()
        self.b.nsync()
        self.assertEqual(self.hints(), [])

    def test_a_forget_after_a_reinstall_says_nothing(self):
        self.both_have_gimp()
        for what in ("removed", "add", "forget"):
            self.programs(self.a, what, "flatpak", "org.gimp.GIMP")
        self.a.nsync()
        self.b.nsync()
        self.assertEqual(self.hints(), [])

    def test_a_removal_here_clears_the_hint_at_once(self):
        self.both_have_gimp()
        self.programs(self.a, "removed", "flatpak", "org.gimp.GIMP")
        self.programs(self.a, "removed", "plugin", "slack")
        self.a.nsync()
        self.b.nsync()
        self.assertEqual(self.hints(), ["flatpak:org.gimp.GIMP", "plugin:slack"])
        self.programs(self.b, "removed", "flatpak", "org.gimp.GIMP")
        self.assertEqual(self.hints(), ["plugin:slack"])
        self.assertNotIn("GIMP", self.b.nsync("status").stdout)
        # The mark stays for a third machine that hasn't synced yet
        self.assertIn("removed:flatpak:org.gimp.GIMP", self.b.get("programs"))
        # Installed again here: back on the list, nothing to remove
        self.programs(self.b, "add", "plugin", "slack")
        self.assertEqual(self.hints(), [])

    def test_a_removal_here_keeps_what_is_still_to_be_said(self):
        self.both_have_gimp()
        self.programs(self.a, "removed", "flatpak", "org.gimp.GIMP")
        self.a.nsync()
        self.b.nsync("--no-programs")
        self.programs(self.b, "removed", "plugin", "home-assistant")
        self.b.nsync()
        self.assertEqual(self.hints(), ["flatpak:org.gimp.GIMP"])

    def test_a_plugin_that_comes_with_an_update_is_offered_again(self):
        self.programs(self.a, "add", "plugin", "newer")
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.programs(self.b, "install", "--yes", code=None)
        r = json.loads(self.b.nsync("--json").stdout)["programs"]
        self.assertIn("plugin:newer", [m["key"] for m in r["unavailable"]])
        has = self.b.has()
        has["plugins"]["newer"] = {}          # nightdrive update brought it
        self.b.machine(has)
        r = json.loads(self.b.nsync("--json").stdout)["programs"]
        self.assertIn("plugin:newer", [m["key"] for m in r["missing"]])

    def test_a_join_keeps_what_was_on_the_list_before(self):
        self.a.nsync("join", "--name", "a")
        self.programs(self.b, "add", "dnf", "ripgrep")         # installed before b joined
        self.b.nsync("join", "--name", "b")
        self.assertIn("dnf:ripgrep", self.b.get("programs"))
        self.assertIn("flatpak:org.gimp.GIMP", self.b.get("programs"))
        self.a.nsync()
        self.assertIn("dnf:ripgrep", self.a.get("programs"))

    def test_a_seed_that_couldnt_read_is_tried_again(self):
        has = dict(A_HAS, unread=True)
        self.a.machine(has)
        out = self.a.nsync("join", "--name", "a").stdout
        self.assertIn("The programs installed here couldn't be read", out)
        self.assertNotIn("plugin:home-assistant", self.a.get("programs") if os.path.exists(
            os.path.join(self.a.settings, "programs.json")) else {})
        has.pop("unread")
        self.a.machine(has)
        self.a.nsync()
        self.assertIn("plugin:home-assistant", self.a.get("programs"))

    def test_a_web_app_removed_takes_its_ready_made_plugin_along(self):
        self.a.nsync("join", "--name", "a")
        self.programs(self.a, "forget", "webapp", "slack", "https://app.slack.com/client")
        self.assertNotIn("plugin:slack", self.a.get("programs"))
        self.assertIn("webapp:clockify", self.a.get("programs"))

    def test_a_terminal_is_asked_first(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b", "--no-programs")
        out = self.answer_no()
        self.assertIn("From your other machines, to install here:", out)
        self.assertIn("Nothing installed.", out)
        self.assertEqual(self.b.has().get("installed", []), [])

    def test_a_no_keeps_what_isnt_for_this_machine(self):
        self.programs(self.a, "add", "dnf", "htop")
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b")
        self.assertIn("6 programs from the other machines", self.b.nsync("status").stdout)

        def kept():
            self.assertIn("5 programs from the other machines", self.b.nsync("status").stdout)
            state = {p["key"]: p["state"] for p in self.listed(self.b)}
            self.assertEqual(state["dnf:htop"], "unavailable")
            self.assertEqual(state["flatpak:org.gimp.GIMP"], "missing")

        out = self.answer_no("programs", "install")
        self.assertIn("Not for this machine (aarch64), skipped:", out)
        self.assertIn("Nothing installed.", out)
        kept()
        self.b.nsync()
        kept()
        # Offline, dnf can't say: what it said last stands
        self.b.machine(dict(self.b.has(), unasked=["dnf"]))
        self.answer_no("programs", "install")
        kept()
        # Found since (a repository added): offered again
        self.b.machine(dict(self.b.has(), unasked=[], unavailable={}))
        self.answer_no("programs", "install")
        self.assertIn("6 programs from the other machines", self.b.nsync("status").stdout)

    def test_dry_run_says_what_would_come(self):
        self.a.nsync("join", "--name", "a")
        self.b.nsync("join", "--name", "b", "--no-programs")
        self.programs(self.a, "add", "dnf", "ripgrep")
        self.a.nsync()
        out = self.b.nsync("--dry-run").stdout
        self.assertIn("Would offer to install here:", out)
        self.assertIn("ripgrep (dnf)", out)
        self.assertNotIn("dnf:ripgrep", self.b.get("programs"))

    def test_the_seed_is_read_once(self):
        self.a.nsync("join", "--name", "a")
        self.programs(self.a, "forget", "webapp", "clockify")
        self.a.nsync()
        self.assertNotIn("webapp:clockify", self.a.get("programs"))     # not read again from what is installed

    def picked_apps(self):
        """a with two apps that come only when picked (bundled=no), and Mail, which comes with every install."""
        has = json.loads(json.dumps(A_HAS))
        for i in ("forge", "logs"):
            has["plugins"][i] = {"group": "app", "bundled": False}
            has["installed"].append("plugin:" + i)
        has["plugins"]["mail"]["bundled"] = True
        self.a.machine(has)

    def test_the_seed_takes_the_apps_picked(self):
        self.picked_apps()
        self.a.nsync("join", "--name", "a")
        got = self.a.get("programs")
        self.assertIn("plugin:forge", got)
        self.assertIn("plugin:logs", got)
        self.assertNotIn("plugin:mail", got)

    def test_a_machine_seeded_without_its_apps_reads_them_once(self):
        # Seeded before #6186: no mark for the apps, and they aren't on the list
        self.a.nsync("join", "--name", "a")
        os.remove(os.path.join(self.a.env["HOME"], ".local/state/nightdrive/sync/programs-seeded-apps"))
        self.programs(self.a, "forget", "webapp", "clockify")
        self.picked_apps()
        self.programs(self.a, "add", "plugin", "logs")
        self.programs(self.a, "removed", "plugin", "logs")      # as another machine's removal leaves it
        self.a.nsync()
        got = self.a.get("programs")
        self.assertIn("plugin:forge", got)
        self.assertNotIn("plugin:logs", got)
        self.assertNotIn("webapp:clockify", got)        # the rest isn't read again
        self.programs(self.a, "forget", "plugin", "forge")
        self.a.nsync()
        self.assertNotIn("plugin:forge", self.a.get("programs"))


def programs_here(m):
    try:
        with open(os.path.join(m.settings, "machines/b/programs.json")) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


class EntryTest(unittest.TestCase):
    """What another machine's list may hold: each value ends up in a command."""

    def test_bad_ids_and_addresses_are_left_out(self):
        good, bad = programs.entries({
            "dnf:htop": {}, "dnf:-y": {}, "dnf:https://x/a.rpm": {}, "flatpak:org.gimp.GIMP": {}, "flatpak:gimp": {},
            "plugin:keyd": {}, "plugin:ext": {"url": "file:///etc"}, "plugin:Bad": {}, "webapp:ok": {
                "name": "OK", "url": "https://ok.example"}, "webapp:js": {"name": "JS", "url": "javascript:alert(1)"},
            "webapp:nl": {"name": "a\nb", "url": "https://x"}, "rpm:htop": {}, "dnf:x": "not an object",
            # Its file would be webapp-slack: another web app's, written over
            "webapp:chat2": {"name": "Slack", "url": "https://other.example"},
            # webapp-add's tr drops the Kelvin sign's bytes: its file is webapp-slack
            "webapp:kslack": {"name": "\u212aslack", "url": "https://other.example"},
            "webapp:zmir": {"name": "\u0130zmir", "url": "https://izmir.example"}})
        self.assertEqual([e.key for e in good], ["plugin:keyd", "dnf:htop", "flatpak:org.gimp.GIMP", "webapp:ok",
                                                 "webapp:zmir"])
        self.assertEqual(len(bad), 11)

    def test_removed_and_changes(self):
        old, new = b'{"dnf:htop": {}, "flatpak:org.gimp.GIMP": {}}', b'{"dnf:htop": {}, "dnf:ripgrep": {}}'
        self.assertEqual(programs.removed(old, new), ["flatpak:org.gimp.GIMP"])
        marked = b'{"dnf:htop": {}, "dnf:ripgrep": {}, "removed:flatpak:org.gimp.GIMP": {}}'
        self.assertEqual(programs.changes(old, marked), programs.changes(old, new))
        self.assertEqual(programs.removed(marked, new), [])
        self.assertEqual(programs.changes(old, new), ["programs › ripgrep (dnf): added",
                                                      "programs › org.gimp.GIMP (Flatpak): removed"])

    def test_a_join_drops_the_mark_of_what_comes_back(self):
        theirs = {"dnf:jq": {}, "removed:dnf:htop": {}, "removed:dnf:mc": {}}
        self.assertEqual(programs.joined({"dnf:htop": {}, "removed:dnf:jq": {}}, theirs),
                         {"dnf:htop": {}, "dnf:jq": {}, "removed:dnf:mc": {}})


if __name__ == "__main__":
    unittest.main()
