#!/usr/bin/env python3
"""Claude's tools (claude.py, ../mcp.json, #5758): the list it reads, giving a control an action and its undo, and what is refused:
`.github/ci/check.py --test plugins/controllers/lib/claude_test.py`."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import claude  # noqa: E402
import cli  # noqa: E402
import layouts  # noqa: E402
import levels  # noqa: E402
import mapping  # noqa: E402
import window  # noqa: E402

TOOLS = {t["name"]: t for t in json.loads((HERE.parent / "mcp.json").read_text())["tools"]}
STATES = [{"id": "light.study", "domain": "light", "name": "Study light", "dimmable": True, "area": "Study"},
          {"id": "light.old", "domain": "light", "name": "Old lamp"}, {"id": "switch.gate", "domain": "switch", "name": "Gate"},
          {"id": "script.leave", "domain": "script", "name": "Leave"}, {"id": "scene.evening", "domain": "scene", "name": "Evening"},
          {"id": "light.garage", "domain": "light", "name": "Garage"}, {"id": "scene.away", "domain": "scene", "name": "Away"},
          {"id": "scene.arrive", "domain": "scene", "name": "Avaa autotalli"}]
# A Home Assistant that tells its states, and answers set's --check as bin/home-assistant does
HOME = """#!/bin/sh
echo "$NIGHTDRIVE_MCP $NIGHTDRIVE_MCP_OPTIONS $*" >> "$0.log"
case "$1 $2" in
  states*) cat <<'EOF'
%s
EOF
  ;;
  "set switch.gate") echo '{"Device": "Gate", "Note": "Its name says a door, gate or lock"}' ;;
  "set scene.away") echo '{"Device": "Away", "Note": "It uses switch.garage_door, whose name says a door"}' ;;
  "set script.leave") case "$NIGHTDRIVE_MCP_OPTIONS" in *'"unlock": true'*) ;; *) echo "home-assistant: script.leave opens lock.front" >&2; exit 1 ;; esac
    echo '{"Device": "Leave", "Sets": "lock.front"}' ;;
  *) echo '{"Device": "x"}' ;;
esac
""" % json.dumps(STATES)


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.home = Path(self.dir.name) / "home-assistant"
        self.home.write_text(HOME)
        self.home.chmod(0o755)
        (Path(self.dir.name) / "config").write_text("")
        settings = Path(mapping.ndsettings.path(mapping.AREA))
        settings.unlink(missing_ok=True)
        for p in (mock.patch.object(levels.Light, "command", str(self.home)), mock.patch.object(window, "CONFIG", self.dir.name + "/config"),
                  mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        self.allow()

    def allow(self, **options):
        os.environ["NIGHTDRIVE_MCP_OPTIONS_FROM"] = json.dumps({"home-assistant": options})

    def own(self):
        return mapping.ndsettings.read(mapping.AREA)

    def undo(self, out):
        """As the server runs it: mcp.json's undo, filled from the answer"""
        argv = [a.format(**out) for a in TOOLS["controllers_set"]["undo"]]
        self.assertEqual(argv[:3], ["python3", "lib/claude.py", "restore"])
        claude.restore(*argv[3:])


class SetTest(Case):
    def test_the_first_knob_dims_the_study(self):
        out = claude.put("launchkey-mk3", "knob1", "ha.dim:light.study")
        self.assertEqual(self.own(), {"launchkey-mk3.knob1": "ha.dim:light.study"})
        self.assertEqual((out["device"], out["control"], out["does"]), ("Launchkey MK3", "Knob 1", "Home Assistant: Dim a light (Study light)"))
        self.undo(out)
        self.assertEqual(mapping.actions(layouts.load()[0])["knob1"], "volume.system")
        self.assertIsNone(self.own().get("launchkey-mk3.knob1"), "as it came again, not a pick of the same")

    def test_undo_puts_back_what_was_there(self):
        for was in ("", "volume.call", "robot.dance"):    # none, a pick, one of a newer version's
            mapping.ndsettings.update(mapping.AREA, {"launchkey-mk3.knob1": was})
            self.undo(claude.put("launchkey-mk3", "knob1", "volume.deck"))
            self.assertEqual(self.own()["launchkey-mk3.knob1"], was)

    def test_none_and_default(self):
        self.assertEqual(claude.put("xbox", "a", "none")["does"], "nothing")
        self.assertEqual(self.own()["xbox.a"], "")
        self.assertEqual(claude.put("xbox", "a", "default")["action"], "key.enter")

    def refused(self, why, *args):
        with self.assertRaisesRegex(cli.Wrong, why):
            claude.put(*args)
        self.assertEqual(self.own(), {}, "nothing changed")

    def test_refused(self):
        self.refused("has no light.nowhere", "launchkey-mk3", "knob1", "ha.dim:light.nowhere")
        self.refused("can't be dimmed", "launchkey-mk3", "knob1", "ha.dim:light.old")
        self.refused("isn't for that", "launchkey-mk3", "pad1", "ha.dim:light.study")
        self.refused("has no knob9", "launchkey-mk3", "knob9", "volume.deck")
        self.refused("no controller piano", "piano", "knob1", "volume.deck")

    def test_no_home_assistant(self):
        self.home.write_text("#!/bin/sh\necho 'home-assistant: not reached' >&2\nexit 1\n")
        self.refused("didn't answer .not reached.", "launchkey-mk3", "knob1", "ha.dim:light.study")
        os.remove(window.CONFIG)
        self.refused("isn't set up", "launchkey-mk3", "knob1", "ha.dim:light.study")

    def test_nothing_that_opens_a_door(self):
        """Not even with Unlock and open on: that is for the card, once, and a pad is bumped"""
        self.refused("opens lock.front", "launchkey-mk3", "pad9", "ha.run:script.leave")
        self.refused("looks like a door's", "launchkey-mk3", "pad9", "ha.toggle:switch.gate")
        self.refused("looks like a door's", "launchkey-mk3", "pad9", "ha.run:scene.arrive")     # its members don't tell
        self.refused("by what it uses", "launchkey-mk3", "pad9", "ha.run:scene.away")
        self.assertEqual(claude.card("launchkey-mk3", "pad9", "ha.toggle:light.garage")["Does"], "Home Assistant: On and off (Garage)")
        os.environ["NIGHTDRIVE_MCP_OPTIONS_FROM"] = "oops"
        self.refused("opens lock.front", "launchkey-mk3", "pad9", "ha.run:script.leave")
        self.assertIn('1 {} states', Path(str(self.home) + ".log").read_text(), "asked as Claude, with no choice on")
        self.allow(unlock=True, presence=True)
        self.refused("opens lock.front", "launchkey-mk3", "pad9", "ha.run:script.leave")
        self.refused("looks like a door's", "launchkey-mk3", "pad9", "ha.toggle:switch.gate")
        self.assertIn('1 {"unlock": false, "presence": true} set', Path(str(self.home) + ".log").read_text())

    def test_no_control_becomes_an_enter(self):
        """Enter is Allow on Claude's own card; the one the Xbox controller came with is still given back"""
        self.refused("no control an Enter", "launchkey-mk3", "pad9", "key.enter")
        self.assertEqual(claude.put("xbox", "a", "default")["action"], "key.enter")

    def test_home_assistants_ask_every_time(self):
        """As Claude's Home Assistant tools do: a pad isn't the way around the card"""
        self.assertEqual(TOOLS["controllers_set"]["asks_if"], ["python3", "lib/claude.py", "asks", "{device}", "{control}", "{action}"])
        for action, said in (("ha.run:script.leave", "yes"), ("ha.toggle:switch.a", "yes"), ("ha.dim:light.study", "yes"),
                             ("volume.system", "no"), ("none", "no"), ("default", "no")):
            r = subprocess.run(["python3", "lib/claude.py", "asks", "xbox", "a", action], cwd=HERE.parent, capture_output=True, text=True)
            self.assertEqual((r.stdout, r.returncode), (said + "\n", 0), action)
        # Enter back on a button the user took it from: Enter is Allow on Claude's own card
        mapping.ndsettings.update(mapping.AREA, {"xbox.a": ""})
        self.assertEqual((claude.asks("xbox", "a", "default"), claude.asks("xbox", "b", "default")), ("yes", "no"))

    def test_the_card_names_the_thing(self):
        self.assertEqual(claude.card("launchkey-mk3", "pad9", "ha.run:scene.evening"),
                         {"Control": "Launchkey MK3, Pad 9", "Does": "Home Assistant: Run a scene or a script (Evening)"})
        self.assertEqual(claude.card("xbox", "a", "default")["Does"], "Desktop: Open what is picked")
        with self.assertRaisesRegex(cli.Wrong, "looks like a door's"):
            claude.card("launchkey-mk3", "pad9", "ha.toggle:switch.gate")
        self.assertEqual(self.own(), {}, "a card changes nothing")

    def test_home_assistant_is_no_in_access(self):
        for right in ("read", "modify"):
            access = Path(self.dir.name) / "access.py"
            access.write_text(f"import sys\nprint('no' if sys.argv[1:] == ['value', 'home-assistant', '{right}'] else 'allow')\n")
            with mock.patch.object(claude, "ACCESS", str(access)):
                self.refused("says No to Home Assistant", "launchkey-mk3", "knob1", "ha.dim:light.study")
        with mock.patch.object(claude, "ACCESS", "/nonexistent"):
            self.refused("says No to Home Assistant", "launchkey-mk3", "knob1", "ha.dim:light.study")
            claude.put("launchkey-mk3", "knob1", "volume.deck")     # the rest is Controllers' own


class ListTest(Case):
    def test_whole(self):
        got = claude.listing()
        self.assertEqual([d["id"] for d in got["devices"]], [d.id for d in layouts.load()])
        self.assertFalse(got["service_running"])
        knob = got["devices"][0]["controls"][0]
        self.assertEqual((knob["id"], knob["action"], knob["signal"]), ("knob1", "volume.system", "launchkey.knob.1"))
        self.assertEqual({a["id"] for a in got["actions"]}, set(mapping.ACTIONS))
        self.assertEqual([d["id"] for d in claude.listing("xbox")["devices"]], ["xbox"])
        with self.assertRaises(cli.Wrong):
            claude.listing("piano")

    def test_what_access_keeps_isnt_listed(self):
        mapping.ndsettings.update(mapping.AREA, {"launchkey-mk3.knob1": "ha.dim:light.study"})
        self.assertEqual(claude.listing()["devices"][0]["controls"][0]["action"], "ha.dim:light.study")
        access = Path(self.dir.name) / "access.py"
        access.write_text("print('no')\n")
        with mock.patch.object(claude, "ACCESS", str(access)):
            self.assertEqual(claude.listing()["devices"][0]["controls"][0]["action"], "ha.dim")


class ToolsTest(unittest.TestCase):
    def test_the_server_takes_them(self):
        # In a process of its own: the server has a levels.py too
        ask = ("import json, registry; tools, problems = registry.read_file(registry.REPO / 'plugins/controllers/mcp.json', "
               "registry.REPO / 'plugins/controllers', 'controllers'); print(json.dumps([[t.name for t in tools], problems]))")
        r = subprocess.run([sys.executable, "-c", ask], cwd=HERE.parents[2] / "config/mcp", capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout or "null"), [["controllers_list", "controllers_set"], []], r.stderr)

    def test_every_id_fits_the_schema(self):
        p = {k: re.compile(v["pattern"]) for k, v in TOOLS["controllers_set"]["inputSchema"]["properties"].items()}
        for d in layouts.load():
            self.assertRegex(d.id, p["device"])
            for c in d.controls:
                self.assertRegex(c, p["control"])
        for a in [*mapping.ACTIONS, "none", "default", "ha.dim:light.study_2"]:
            self.assertRegex(a, p["action"])

    def test_run_as_the_server_runs_it(self):
        r = subprocess.run(["python3", "lib/claude.py", "set", "piano", "knob1", "none"], cwd=HERE.parent, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("no controller piano", r.stderr)


if __name__ == "__main__":
    unittest.main()
