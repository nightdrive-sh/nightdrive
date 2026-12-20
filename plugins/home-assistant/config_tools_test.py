#!/usr/bin/env python3
"""Claude's Home Assistant scripts, automations and services (#5553): home_assistant_scripts, _automations,
_script_save, _automation_save, _script_delete, _automation_delete and _service as mcp.json has them, each call
expanded as Nightdrive's MCP server does (config/mcp/run.py: the card, the before, the command, the undo) and run
against a stand-in Home Assistant (fake_ha.py), in this process so the stand-in's address counts as home.
- A script that vacuums the rooms one at a time and waits at the dock between them is saved, listed and runs.
- A save and a delete are undone: the config before back, or the new one gone.
- An automation is made, changed and deleted, each undone; changing or deleting one needs the automations choice.
- Without Access's choices nothing is saved or called that unlocks, opens or disarms, turns an automation on or off,
  or says whether anyone is home.
`.github/ci/check.py --test plugins/home-assistant/config_tools_test.py`. Nothing is sent anywhere."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "config" / "mcp"))
import registry  # noqa: E402
import run  # noqa: E402
from fake_ha import FakeHA  # noqa: E402
from home_assistant_test import ha  # noqa: E402

client = ha.client
ROBOT = {"state": "docked", "attributes": {"friendly_name": "Robot"}}
ROOMS = [16, 17, 18]
VACUUM = {
    "alias": "Imuroi huone kerrallaan",
    "mode": "single",
    "sequence": [{"repeat": {"for_each": ROOMS, "sequence": [
        {"action": "vacuum.send_command", "target": {"entity_id": "vacuum.robot"},
         "data": {"command": "app_segment_clean", "params": ["{{ repeat.item }}"]}},
        {"wait_template": "{{ is_state('vacuum.robot', 'cleaning') }}", "timeout": "00:02:00"},
        {"wait_template": "{{ is_state('vacuum.robot', 'docked') }}"},
        {"delay": {"minutes": 1}}]}}]}
LEAK = {"alias": "Leak alarm", "triggers": [{"trigger": "state", "entity_id": "binary_sensor.leak", "to": "on"}],
        "actions": [{"action": "notify.notify", "data": {"message": "Leak!"}}]}
ALL = {"unlock": True, "automations": True, "presence": True}


class Refused(Exception):
    pass


class Tools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = tmp.name
        self.ha = FakeHA({"vacuum.robot": ROBOT, "lock.front": {"state": "locked", "attributes": {}},
                          "alarm_control_panel.house": {"state": "armed_away", "attributes": {}}},
                         automations={"leak": LEAK})
        self.addCleanup(self.ha.stop)
        Path(d, "config").write_text(f'HA_URLS="{self.ha.url}"\nHA_TOKEN={self.ha.token}\n')
        for name, value in (("CONFIG", d + "/config"), ("CACHE", d + "/url"), ("RUNTIME", d),
                            ("TOKEN_CACHE", d + "/token"), ("TOKEN_FAILED", d + "/token-failed"), ("ASKED", d + "/a")):
            p = mock.patch.object(client, name, value)
            p.start()
            self.addCleanup(p.stop)
        for p in (mock.patch.object(client.network, "current", return_value=None),
                  mock.patch.object(client.network, "route", side_effect=lambda u, n: (u, None)),
                  mock.patch.object(client.Client, "ask_home"), mock.patch.object(ha.configs, "WAIT", ())):
            p.start()
            self.addCleanup(p.stop)
        tools, problems = registry.read_file(HERE / "mcp.json", HERE, "home-assistant")
        self.assertEqual(problems, [])
        self.tools = {t.name: t for t in tools}

    def invoke(self, argv, options):
        """One argv as the server runs it (NIGHTDRIVE_MCP=1, Access's choices), its JSON output; Refused with its
        message when it exits non-zero"""
        self.assertEqual(argv[0], "home-assistant")
        out, err = io.StringIO(), io.StringIO()
        env = {"NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_MCP_OPTIONS": json.dumps(options)}
        with mock.patch.dict(os.environ, env), redirect_stdout(out), redirect_stderr(err):
            try:
                with mock.patch.object(sys, "argv", argv):
                    ha.main()   # as the command runs: Home Assistant's HTTP errors in a line
            except SystemExit as e:
                if e.code:
                    raise Refused(err.getvalue().strip()) from None
        text = out.getvalue().strip()
        return json.loads(text) if text.startswith(("{", "[")) else text

    def call(self, name, args, options=None):
        """Claude's call: (output, the card's rows, the undo's argv)"""
        tool, options = self.tools[name], options or {}
        run.check(tool, args)
        rows = self.invoke(run.expand(tool.spec["card"], args), options) if "card" in tool.spec else None
        if "asks_if" in tool.spec:
            self.assertEqual(self.invoke(run.expand(tool.spec["asks_if"], args), options), "yes")
        before = self.invoke(run.expand(tool.spec["before"], args), options) if "before" in tool.spec else None
        argv, stdin = run.prepare(tool, args)
        self.assertIsNone(stdin)
        out = self.invoke(argv, options)
        undo = run.undo_argv(tool, args, run.result(json.dumps(out)), before) if "undo" in tool.spec else None
        return out, rows, undo


class Scripts(Tools):
    def test_vacuum_rooms_one_by_one(self):
        out, rows, undo = self.call("home_assistant_script_save", {"id": "vacuum_rooms", "config": VACUUM})
        self.assertEqual(rows["Script"], "Imuroi huone kerrallaan")
        self.assertEqual(rows["Is"], "new")
        self.assertIn("repeat for each of 3: (vacuum.send_command vacuum.robot", rows["Does"])
        self.assertIn("wait 1 minute", rows["Does"])
        self.assertEqual((out["entity"], out["created"], out["name"]),
                         ("script.vacuum_rooms", True, "Imuroi huone kerrallaan"))
        self.assertEqual(self.ha.scripts["vacuum_rooms"], VACUUM)
        # In Home Assistant's list, its config as it was saved, and it runs
        listed, _, _ = self.call("home_assistant_scripts", {"search": "imuroi"})
        self.assertEqual(listed, [{"id": "vacuum_rooms", "entity": "script.vacuum_rooms",
                                   "name": "Imuroi huone kerrallaan", "state": "off"}])
        one, _, _ = self.call("home_assistant_scripts", {"id": "vacuum_rooms"})
        self.assertEqual(one["config"], VACUUM)
        self.invoke(["home-assistant", "set", "script.vacuum_rooms", "run"], {})
        self.assertEqual(self.ha.calls[-1], ("script.turn_on", {"entity_id": "script.vacuum_rooms"}))
        # Undo: none was there, so it goes
        self.assertEqual(undo, ["home-assistant", "script", "restore", "vacuum_rooms", "none"])
        self.invoke(undo, {})
        self.assertNotIn("vacuum_rooms", self.ha.scripts)
        self.assertNotIn("script.vacuum_rooms", self.ha.states)

    def test_replace_and_undo(self):
        self.call("home_assistant_script_save", {"id": "vacuum_rooms", "config": VACUUM})
        shorter = {**VACUUM, "alias": "Imuroi keittiö", "sequence": VACUUM["sequence"][0]["repeat"]["sequence"][:1]}
        out, rows, undo = self.call("home_assistant_script_save", {"id": "vacuum_rooms", "config": shorter})
        self.assertEqual(rows["Is"], "replaces “Imuroi huone kerrallaan”")
        self.assertFalse(out["created"])
        self.assertEqual(self.ha.scripts["vacuum_rooms"], shorter)
        self.invoke(undo, {})
        self.assertEqual(self.ha.scripts["vacuum_rooms"], VACUUM)

    def test_delete_and_undo(self):
        self.call("home_assistant_script_save", {"id": "vacuum_rooms", "config": VACUUM})
        out, rows, undo = self.call("home_assistant_script_delete", {"id": "vacuum_rooms"})
        self.assertEqual((rows["Script"], out["entity"]), ("Imuroi huone kerrallaan", "script.vacuum_rooms"))
        self.assertNotIn("vacuum_rooms", self.ha.scripts)
        self.invoke(undo, {})
        self.assertEqual(self.ha.scripts["vacuum_rooms"], VACUUM)
        self.assertIn("script.vacuum_rooms", self.ha.states)

    def test_home_assistants_own_refusal(self):
        with self.assertRaisesRegex(Refused, "no sequence"):
            self.call("home_assistant_script_save", {"id": "x", "config": {"alias": "X"}})
        with self.assertRaisesRegex(Refused, r"didn't take it: Message malformed"):
            self.invoke(["home-assistant", "script", "save", "x", '{"sequence": []}'], {})

    def test_access(self):
        def refused(config, options=None):
            with self.assertRaises(Refused) as e:
                self.call("home_assistant_script_save", {"id": "x", "config": {"sequence": config}}, options)
            self.assertIn("don't try it another way", str(e.exception))
            self.assertNotIn("x", self.ha.scripts)
            return str(e.exception)
        self.assertIn("lock.front", refused([{"action": "lock.unlock", "target": {"entity_id": "lock.front"}}]))
        refused([{"action": "alarm_control_panel.alarm_disarm", "entity_id": "alarm_control_panel.house"}])
        refused([{"action": "cover.open_cover", "target": {"area_id": "garage"}}])
        self.assertIn("automation on or off", refused([{"action": "automation.turn_off",
                                                         "entity_id": "automation.leak_alarm"}]))
        self.assertIn("anyone is home", refused([{"action": "input_boolean.turn_off",
                                                   "entity_id": "input_boolean.someone_home"}]))
        # Through Home Assistant's own turn_off, by an area, or a template (review of #5553)
        refused([{"action": "homeassistant.turn_off", "target": {"entity_id": "automation.leak_alarm"}}])
        refused([{"action": "homeassistant.toggle", "target": {"area_id": "kitchen"}}])
        refused([{"action": "{{ 'automation.turn_off' }}"}], {"unlock": True})
        # Where people are: a person, a phone, a zone's count, in a template too, or what reads states unnamed
        refused([{"action": "device_tracker.see", "data": {"dev_id": "phone", "location_name": "not_home"}}])
        self.assertIn("person.jari", refused([{"variables": {"p": "{{ states('person.jari') }}"}},
                                              {"stop": "done", "response_variable": "p"}]))
        refused([{"variables": {"n": "{{ states.zone.home.state }}"}}])
        refused([{"variables": {"n": "{{ states.person | list }}"}}])
        refused([{"action": "conversation.process", "data": {"text": "is anyone home?"}}])
        # Locking, arming and the rest are Claude's, templates that name what they read too; with the choices all
        self.call("home_assistant_script_save", {"id": "wait", "config": {"sequence": [
            {"wait_template": "{{ is_state('vacuum.robot', 'docked') and states('vacuum.robot') != 'error' }}"}]}})
        self.call("home_assistant_script_save", {"id": "night", "config": {"sequence": [
            {"action": "lock.lock", "entity_id": "lock.front"},
            {"action": "alarm_control_panel.alarm_arm_night", "entity_id": "alarm_control_panel.house"}]}})
        _, rows, _ = self.call("home_assistant_script_save", {"id": "open", "config": {"sequence": [
            {"action": "lock.unlock", "entity_id": "lock.front"}]}}, ALL)
        self.assertEqual(rows["Does"], "lock.unlock lock.front")
        self.assertIn("open", self.ha.scripts)


class Automations(Tools):
    NEW = {"alias": "Vacuum when away", "triggers": [{"trigger": "time", "at": "10:00:00"}],
           "conditions": [{"condition": "state", "entity_id": "vacuum.robot", "state": "docked"}],
           "actions": [{"action": "script.turn_on", "target": {"entity_id": "script.vacuum_rooms"}}]}

    def test_create_change_delete_with_undo(self):
        # What it runs is read too: a script that isn't there could open anything, so it's saved first
        self.call("home_assistant_script_save", {"id": "vacuum_rooms", "config": VACUUM})
        out, rows, undo_new = self.call("home_assistant_automation_save", {"id": "vacuum_10", "config": self.NEW})
        self.assertEqual(rows, {"Automation": "Vacuum when away", "Is": "new", "When": "at 10:00:00",
                                "Only if": "vacuum.robot is docked", "Does": "script.turn_on script.vacuum_rooms"})
        self.assertEqual((out["entity"], out["created"]), ("automation.vacuum_when_away", True))
        listed, _, _ = self.call("home_assistant_automations", {})
        self.assertEqual({a["id"] for a in listed}, {"leak", "vacuum_10"})
        # Changing it: Claude's own new one is an existing automation as any other, so it needs the choice
        later = {**self.NEW, "triggers": [{"trigger": "time", "at": "11:00:00"}]}
        with self.assertRaisesRegex(Refused, "not change or delete"):
            self.call("home_assistant_automation_save", {"id": "vacuum_10", "config": later})
        _, rows, undo_change = self.call("home_assistant_automation_save", {"id": "vacuum_10", "config": later}, ALL)
        self.assertEqual((rows["Is"], rows["When"]), ("replaces “Vacuum when away”", "at 11:00:00"))
        self.assertEqual(self.ha.automations["vacuum_10"]["triggers"][0]["at"], "11:00:00")
        self.invoke(undo_change, {})
        self.assertEqual(self.ha.automations["vacuum_10"]["triggers"][0]["at"], "10:00:00")
        # Deleting one: the choice too, and undone it is back as it was
        with self.assertRaisesRegex(Refused, "not change or delete"):
            self.call("home_assistant_automation_delete", {"id": "leak"})
        self.assertIn("leak", self.ha.automations)
        _, rows, undo_delete = self.call("home_assistant_automation_delete", {"id": "leak"}, ALL)
        self.assertEqual(rows["When"], "binary_sensor.leak to on")
        self.assertNotIn("leak", self.ha.automations)
        self.invoke(undo_delete, {})
        self.assertEqual(self.ha.automations["leak"], {"id": "leak", **LEAK})
        self.assertEqual(self.ha.state("automation.leak_alarm")["state"], "on")
        # The first save's undo: the new one goes
        self.invoke(undo_new, {})
        self.assertNotIn("vacuum_10", self.ha.automations)

    def test_undo_puts_back_a_blueprints(self):
        """What was there goes back whatever it is: Claude's checks are for what it writes (review of #5553)"""
        self.ha.automations["bp"] = {"alias": "Motion light", "use_blueprint": {"path": "motion_light.yaml",
                                                                                "input": {"x": 1}}}
        self.ha.reload()
        _, _, undo = self.call("home_assistant_automation_delete", {"id": "bp"}, ALL)
        self.assertNotIn("bp", self.ha.automations)
        self.invoke(undo, {})
        self.assertEqual(self.ha.automations["bp"]["use_blueprint"]["path"], "motion_light.yaml")

    def test_needs_triggers(self):
        with self.assertRaisesRegex(Refused, "no triggers"):
            self.call("home_assistant_automation_save", {"id": "a", "config": {"actions": [{"delay": 1}]}})


class Service(Tools):
    def test_vacuum_command(self):
        data = {"entity_id": "vacuum.robot", "command": "app_segment_clean", "params": [16]}
        out, rows, _ = self.call("home_assistant_service", {"service": "vacuum.send_command", "data": data})
        self.assertEqual(rows, {"Service": "vacuum.send_command", "Devices": "Robot (vacuum.robot)"})
        self.assertEqual(self.ha.calls, [("vacuum.send_command", data)])
        self.assertEqual(out, {"service": "vacuum.send_command", "changed": [{"id": "vacuum.robot", "state": "docked"}]})

    def test_target_and_response(self):
        self.ha.responses["weather.get_forecasts"] = {"weather.home": {"forecast": []}}
        out, _, _ = self.call("home_assistant_service", {"service": "weather.get_forecasts",
                                                         "data": {"target": {"entity_id": "weather.home"},
                                                                  "type": "daily"}})
        self.assertEqual(self.ha.calls, [("weather.get_forecasts", {"entity_id": "weather.home", "type": "daily"})])
        self.assertEqual(out["response"], {"weather.home": {"forecast": []}})

    def test_access(self):
        self.ha.scripts["opener"] = {"sequence": [{"action": "lock.unlock", "entity_id": "lock.front"}]}
        self.ha.reload()
        for service, data in (("lock.unlock", {"entity_id": "lock.front"}), ("lock.open", {}),
                              ("alarm_control_panel.alarm_disarm", {"entity_id": "alarm_control_panel.house"}),
                              ("script.turn_on", {"entity_id": "script.opener"}), ("script.opener", {}),
                              ("automation.turn_off", {"entity_id": "automation.leak_alarm"}),
                              ("input_boolean.turn_on", {"entity_id": "input_boolean.away_mode"}),
                              ("homeassistant.turn_off", {"entity_id": "automation.leak_alarm"}),
                              ("homeassistant.turn_off", {"label_id": "guards"}),
                              ("device_tracker.see", {"dev_id": "phone", "location_name": "not_home"}),
                              ("conversation.process", {"text": "is anyone home?"})):
            with self.subTest(service=service), self.assertRaisesRegex(Refused, "don't try it another way"):
                self.call("home_assistant_service", {"service": service, "data": data})
        self.assertEqual(self.ha.calls, [])
        _, rows, _ = self.call("home_assistant_service", {"service": "script.turn_on",
                                                          "data": {"entity_id": "script.opener"}}, ALL)
        self.assertEqual(rows["Sets"], "lock.front")
        self.call("home_assistant_service", {"service": "lock.lock", "data": {"entity_id": "lock.front"}})
        self.assertEqual([c[0] for c in self.ha.calls], ["script.turn_on", "lock.lock"])
        # A call's changed states leave out where people are
        self.ha.devices["person.jari"] = {"state": "home", "attributes": {}}
        self.ha.reload()
        out, _, _ = self.call("home_assistant_service", {"service": "homeassistant.update_entity",
                                                         "data": {"entity_id": ["vacuum.robot", "person.jari"]}}, ALL)
        self.assertEqual(len(out["changed"]), 2)
        self.ha.devices["binary_sensor.hall"] = {"state": "on", "attributes": {"device_class": "motion"}}
        self.ha.reload()
        out, _, _ = self.call("home_assistant_service", {"service": "homeassistant.update_entity",
                                                         "data": {"entity_id": ["vacuum.robot"]}})
        self.assertEqual(out["changed"], [{"id": "vacuum.robot", "state": "docked"}])


if __name__ == "__main__":
    unittest.main()
