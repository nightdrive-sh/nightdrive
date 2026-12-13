#!/usr/bin/env python3
"""What a press does and what asks first (#5068), against a made-up Home Assistant (fakehouse.py):
`.github/ci/check.py --test plugins/home/act_test.py`.
- Locking, closing and everything harmless is done at once; unlocking, opening, and a scene, a script, a switch or a
  button that may open something gives its question instead and does nothing until it is answered.
- A question names the thing as Home Assistant does. What can't be read asks; only such a script can be trusted, on this
  machine, and one that turns out to open something asks all the same.
- The states the window gets of each kind, and a sensor's day as a curve."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "lib"))
import fakehouse  # noqa: E402
import ha  # noqa: E402
import act  # noqa: E402
import cli  # noqa: E402
import guard  # noqa: E402
import history  # noqa: E402
import layout  # noqa: E402
import things  # noqa: E402


class House(unittest.TestCase):
    def setUp(self):
        self.house = fakehouse.House()
        self.house.__enter__()
        self.addCleanup(self.house.__exit__)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"HOME": tmp.name, "XDG_STATE_HOME": f"{tmp.name}/state"})
        env.start()
        self.addCleanup(env.stop)
        # The connection itself, past the choice of an address (client_test.py has that)
        self.c = ha.client.Client.__new__(ha.client.Client)
        self.c.cfg, self.c.tok, self.c.host = {}, fakehouse.TOKEN, None
        self.c.base = f"http://127.0.0.1:{self.house.port}"
        scripts = mock.patch.dict(fakehouse.SCRIPTS)
        scripts.start()
        self.addCleanup(scripts.stop)

    def do(self, *args, **kw):
        """(the question or None, the services called for it)"""
        self.house.calls.clear()
        ask = act.do(self.c, *args, **kw)
        return ask, [name for name, _ in self.house.calls]

    def thing(self, eid, state, **attrs):
        self.house.states[eid] = {"state": state, "attributes": attrs}


class Act(House):
    def test_at_once(self):
        for args, service in {
            ("lock.front_door", "lock"): "lock.lock", ("cover.garage", "close"): "cover.close_cover",
            ("cover.garage", "stop"): "cover.stop_cover", ("switch.coffee", "off"): "switch.turn_off",
            ("fan.bathroom", "on"): "fan.turn_on", ("scene.evening", "run"): "scene.turn_on",
            ("script.good_night", "run"): "script.turn_on", ("script.lock_up", "run"): "script.turn_on",
            ("button.restart", "run"): "button.press", ("climate.living", "set", "21"): "climate.set_temperature",
            ("number.target_soc", "set", "90"): "number.set_value", ("input_number.volume", "set", "5"): "input_number.set_value",
            ("light.kitchen_table", "warmth", "2700"): "light.turn_on",
        }.items():
            self.assertEqual(self.do(*args), (None, [service]), args)

    def test_asks_first(self):
        for eid, action in (("lock.front_door", "unlock"), ("cover.garage", "open"), ("cover.blinds", "open"), ("scene.leaving", "run"),
                            ("script.night_light", "run"), ("script.unread", "run"), ("switch.garage_relay", "on"),
                            ("switch.garage_relay", "off"), ("input_button.gate", "run")):
            ask, called = self.do(eid, action)
            self.assertTrue(ask, eid)
            self.assertEqual(called, [], eid)
            self.assertEqual(ask["name"], fakehouse.STATES[eid][1]["friendly_name"])
            self.assertEqual(ask["trustable"], eid == "script.unread", eid)
            ask, called = self.do(eid, action, yes=True)
            self.assertEqual((ask, len(called)), (None, 1), eid)

    def test_what_opens_through_something_else(self):
        self.thing("switch.relay_4", "off", friendly_name="Etuoven avaus")
        self.thing("switch.all", "off", friendly_name="All", entity_id=["switch.relay_4"])
        self.thing("scene.x", "unknown", friendly_name="X", entity_id=["switch.relay_4"])
        fakehouse.SCRIPTS["outer"] = {"sequence": [{"action": "script.inner"}]}
        fakehouse.SCRIPTS["inner"] = {"sequence": [{"choose": [{"sequence": [{"action": "switch.turn_on", "target": {"entity_id": "switch.relay_4"}}]}]}]}
        fakehouse.SCRIPTS["device"] = {"sequence": [{"device_id": "abc", "domain": "switch", "type": "turn_on", "entity_id": "0f3"}]}
        fakehouse.SCRIPTS["area"] = {"sequence": [{"action": "switch.turn_on", "target": {"area_id": "hall"}}]}
        fakehouse.SCRIPTS["porch"] = {"sequence": [{"action": "shell_command.x"}]}
        self.thing("group.entrance", "off", friendly_name="Entrance", entity_id=["switch.relay_4"])
        self.thing("scene.hub", "unknown", friendly_name="Come home")                       # doesn't say what it sets
        one = lambda action, **more: {"sequence": [{"action": action, **more}]}  # noqa: E731
        fakehouse.SCRIPTS.update({
            "group": one("homeassistant.turn_on", target={"entity_id": "group.entrance"}),
            "shell": one("shell_command.open_garage_door"), "rest": one("rest_command.unlock_front_door"), "plain_shell": one("shell_command.run_it"),
            "mqtt": one("mqtt.publish", data={"topic": "zigbee2mqtt/front_door_lock/set", "payload": "UNLOCK"}),
            "valve": one("valve.open_valve", target={"entity_id": "valve.garage_gate"}), "hub": one("scene.turn_on", target={"entity_id": "scene.hub"})})
        more = ("group", "shell", "rest", "plain_shell", "mqtt", "valve", "hub", "auto")
        fakehouse.SCRIPTS["auto"] = one("automation.trigger", target={"entity_id": "automation.arrive"})
        self.thing("automation.arrive", "on", friendly_name="Arrive", id="77")
        fakehouse.AUTOMATIONS["77"] = {"actions": [{"action": "switch.turn_on", "target": {"entity_id": "switch.relay_4"}}]}
        self.addCleanup(fakehouse.AUTOMATIONS.clear)
        self.thing("button.nuki_unlatch", "unknown", friendly_name="Nuki unlatch")
        self.thing("button.entrance_open", "unknown", friendly_name="Entrance open")
        for name in ("outer", "inner", "device", "area", *more):
            self.thing("script." + name, "off", friendly_name="Night light")
        self.thing("script.porch", "off", friendly_name="Portin avaus")
        for eid in ("switch.all", "scene.x", "script.outer", "script.inner", "script.device", "script.area", "script.porch",
                    "scene.hub", "button.nuki_unlatch", "button.entrance_open", *("script." + m for m in more)):
            ask, called = self.do(eid, "on" if eid.startswith("switch") else "run")
            self.assertTrue(ask, eid)
            self.assertEqual(called, [], eid)
        self.assertIn("Etuoven avaus", self.do("scene.x", "run")[0]["why"])

    def test_lights_by_a_door_are_lights(self):
        self.thing("scene.hue", "unknown", friendly_name="Relax", group_type="room", group_name="Hall", is_dynamic=False)
        self.thing("light.front_door", "on", friendly_name="Front door light")
        self.thing("scene.porch", "unknown", friendly_name="Porch", entity_id=["light.front_door"])
        self.thing("script.lamp", "off", friendly_name="Lamp")
        fakehouse.SCRIPTS["lamp"] = {"sequence": [{"action": "light.turn_on", "target": {"entity_id": "light.front_door"}},
                                                  {"action": "notify.phone", "data": {"message": "The door light is on"}}]}
        for eid in ("scene.hue", "scene.porch", "script.lamp"):
            self.assertIsNone(self.do(eid, "run")[0], eid)

    def scripts(self, **sequences):
        for name, seq in sequences.items():
            self.thing("script." + name, "off", friendly_name="Night light")
            fakehouse.SCRIPTS[name] = {"sequence": seq}
        return {name: self.do("script." + name, "run")[0] for name in sequences}

    def test_what_cannot_be_told(self):
        """By a device, an event, a command: a door's own words make it certain, the rest the user may trust"""
        asks = self.scripts(
            zwave=[{"action": "zwave_js.set_value", "target": {"device_id": "abc"}, "data": {"command_class": 98, "value": 0}}],
            zwave_device=[{"device_id": "abc", "domain": "zwave_js", "type": "set_lock_usercode"}],
            zigbee=[{"action": "zha.issue_zigbee_cluster_command", "data": {"ieee": "00:11", "cluster_id": 257, "command": 1}}],
            select=[{"action": "select.select_option", "target": {"device_id": "abc"}, "data": {"option": "x"}}],
            event=[{"if": [], "then": [{"event": "evening"}]}], unknown=[{"action": "nuki.do_it"}],
            light_topic=[{"action": "mqtt.publish", "data": {"topic": "zigbee2mqtt/front_door_light/set", "payload": "ON"}}])
        self.assertEqual({n: bool(a) and a["trustable"] for n, a in asks.items()}, dict.fromkeys(asks, True) | {"zwave_device": False})

    def test_what_says_so(self):
        asks = self.scripts(
            remote=[{"action": "remote.send_command", "target": {"entity_id": "remote.hall"}, "data": {"device": "garage", "command": "open"}}],
            said=[{"action": "conversation.process", "data": {"text": "unlock the front door"}}],
            event=[{"event": "open_garage_door"}])
        self.assertEqual({n: bool(a) and a["trustable"] for n, a in asks.items()}, dict.fromkeys(asks, False))

    def test_groups_by_what_is_in_them(self):
        self.thing("light.front_door", "on", friendly_name="Front door light")
        self.thing("group.doors", "on", friendly_name="Doors", entity_id=["lock.front_door", "cover.garage"])
        self.thing("group.hall", "on", friendly_name="Door lights", entity_id=["light.front_door"])
        self.thing("scene.hall", "unknown", friendly_name="Hall", entity_id=["group.hall"])
        self.thing("scene.door", "unknown", friendly_name="Front door lights", entity_id=["light.front_door"])
        self.thing("scene.hue", "unknown", friendly_name="Outside the door Relax", group_type="room", is_dynamic=False)
        for eid in ("scene.hall", "scene.door", "scene.hue"):
            self.assertIsNone(self.do(eid, "run")[0], eid)
        quiet = self.scripts(lock=[{"action": "lock.lock", "target": {"entity_id": "group.doors"}}],
                             close=[{"action": "cover.close_cover", "target": {"entity_id": "group.doors"}}],
                             lamps=[{"action": "homeassistant.turn_on", "target": {"entity_id": "group.hall"}}],
                             when=[{"condition": "template", "value_template": "{{ states.lock.front_door.state == 'locked' }}"},
                                   {"action": "light.turn_on", "target": {"entity_id": "light.front_door"}}])
        self.assertEqual(quiet, dict.fromkeys(quiet))
        loud = self.scripts(all=[{"action": "homeassistant.turn_on", "target": {"entity_id": "group.doors"}}],
                            open=[{"action": "cover.open_cover", "target": {"entity_id": "group.doors"}}])
        self.assertTrue(all(loud.values()), loud)

    def test_names_that_only_sound_so(self):
        for name in ("Outdoor lights", "Doorbell", "Oven", "Indoor fan"):
            self.thing("switch.s", "off", friendly_name=name)
            self.assertEqual(self.do("switch.s", "on"), (None, ["switch.turn_on"]), name)

    def test_trust(self):
        with self.assertRaises(layout.Refused):
            self.do("script.night_light", "run", yes=True, trust=True)          # it can be read, and opens: never
        self.assertEqual(self.house.calls, [])
        self.assertEqual(self.do("script.unread", "run", yes=True, trust=True), (None, ["script.turn_on"]))
        self.assertEqual(guard.trusted(), ["script.unread"])
        self.assertEqual(self.do("script.unread", "run"), (None, ["script.turn_on"]))
        # Once it can be read, what it does counts again
        fakehouse.SCRIPTS["unread"] = {"sequence": [{"action": "lock.unlock", "target": {"entity_id": "lock.front_door"}}]}
        ask, called = self.do("script.unread", "run")
        self.assertEqual((ask["trustable"], called), (False, []))
        guard.set_trusted("script.unread", False)
        self.assertEqual(guard.trusted(), [])

    def test_a_layout_cannot_trust(self):
        layout.save([{"id": "r", "name": "R", "lights": [], "sections": [{"blocks": [
            {"type": "lock", "entity": "lock.front_door", "name": "Night light", "ask": False, "trusted": True}]}]}])
        self.assertEqual(self.do("lock.front_door", "unlock")[0]["name"], "Front door")

    def test_refused(self):
        for args in (("lock.front_door", "open"), ("climate.living", "set", "nan"), ("climate.living", "set", "warm"), ("sensor.outdoor", "on"),
                     ("switch.coffee", "on", "5"), ("number.target_soc", "set"), ("light.kitchen_table", "colour", "red"),
                     ("switch.coffee/../x", "on"), ("alarm_control_panel.a", "disarm")):
            with self.assertRaises(layout.Refused, msg=args):
                self.do(*args)
        self.assertEqual(self.house.calls, [])
        with self.assertRaises(ha.Unreachable):
            self.do("switch.nowhere", "on")

    def test_the_command(self):
        with mock.patch.object(ha, "connect", lambda: self.c):
            def run(*args):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    return cli.main(list(args)), out.getvalue()
            code, said = run("do", "lock.front_door", "unlock")
            self.assertEqual((code, json.loads(said)["ask"]["name"], self.house.calls), (5, "Front door", []))
            self.assertEqual(run("do", "lock.front_door", "unlock", "--yes")[0], 0)
            self.assertEqual(self.house.states["lock.front_door"]["state"], "unlocked")
            devices = {d["id"]: d for d in json.loads(run("devices")[1])}
        self.assertEqual((devices["climate.living"]["type"], devices["climate.living"]["area"]), ("climate", "Living room"))
        self.assertEqual(devices["binary_sensor.back_door"]["detail"], "Open")


class States(unittest.TestCase):
    def test_things(self):
        def thing(eid):
            return things.thing(eid, *fakehouse.STATES[eid])
        heat = thing("climate.living")
        self.assertEqual([heat[k] for k in ("current", "target", "min", "max", "step", "doing")], [20.6, 21.5, 5, 30, 0.5, "heating"])
        self.assertIsNone(thing("climate.bedroom")["target"])
        self.assertEqual((thing("binary_sensor.back_door")["word"], thing("sensor.outdoor")["value"]), ("Open", -3.42))
        self.assertIsNone(thing("sensor.washer")["value"])
        self.assertEqual((thing("switch.garage_relay")["careful"], thing("switch.coffee")["careful"]), (True, False))
        self.assertFalse(things.thing("switch.x", "unavailable", {})["ok"])
        for broken in ({"min": "a", "step": 0}, {"min": None, "max": float("nan")}):
            n = things.thing("number.x", "unknown", broken)
            self.assertEqual((n["value"], n["min"], n["max"], n["step"]), (None, 0, 100, 1))

    def test_colours(self):
        li = ha.light("light.x", *fakehouse.STATES["light.kitchen_ceiling"])
        self.assertEqual((li["warm"], li["warmth"], li["coloured"], li["rgb"]), ([2000, 6500], 2900, True, [255, 180, 110]))
        li = ha.light("light.x", "off", {"supported_color_modes": ["color_temp"], "rgb_color": None})
        self.assertEqual((li["warm"], li["coloured"], li["rgb"]), ([2000, 6500], False, None))


class Curve(House):
    def test_averaged(self):
        self.assertEqual(history.averaged([(0, 1.0), (5, 3.0)], 0, 10, 2), [1.0, 3.0])
        self.assertEqual(history.averaged([(-9, 2.0), (2.5, 4.0), (5, None)], 0, 10, 2), [3.0, None])
        self.assertEqual(history.averaged([], 0, 10, 2), [None, None])

    def test_a_day(self):
        got = history.curves(self.c, ["sensor.outdoor", "sensor.washer"])
        self.assertEqual((list(got), len(got["sensor.outdoor"])), (["sensor.outdoor"], history.POINTS))
        self.assertTrue(all(-7 < p < 0 for p in got["sensor.outdoor"]))


if __name__ == "__main__":
    unittest.main()
