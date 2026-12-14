#!/usr/bin/env python3
"""A made-up Home Assistant for Home's tests and test windows (#5068): its states, services, scripts and history over
REST and the WebSocket, as far as Home uses them, on 127.0.0.1. Nothing here is anyone's home.

  with fakehouse.House() as h:  h.port, h.states, h.calls (the services called), h.drop (ids it forgets)
  python3 plugins/home/fakehouse.py HOME_DIR [PORT]
      fills HOME_DIR (a throwaway home: the plugin's address and token, this network answered as home, a few pages) and
      serves until it is stopped. Then: nightdrive testwin --fill HOME_DIR … -- qs -p plugins/home/app
"""
import base64
import copy
import datetime
import hashlib
import http.server
import json
import math
import sys
import threading
import time
import urllib.parse
import zoneinfo
from pathlib import Path

TOKEN = "made-up"
DIM = ["brightness"]
COLOUR = ["color_temp", "xy"]


def lamp(name, on=True, bright=255, modes=DIM, **more):
    return ("on" if on else "off", {"friendly_name": name, "supported_color_modes": modes,
                                    **({"brightness": bright} if on else {}), **more})


WARM = {"min_color_temp_kelvin": 2000, "max_color_temp_kelvin": 6500}
STATES = {
    "light.kitchen_ceiling": lamp("Kitchen Ceiling", bright=204, modes=COLOUR, color_temp_kelvin=2900, rgb_color=[255, 180, 110], **WARM),
    "light.kitchen_window": lamp("Kitchen Window", on=False),
    "light.kitchen_table": lamp("Kitchen Table", bright=128, modes=COLOUR, rgb_color=[120, 90, 255], **WARM),
    "light.living_floor": lamp("Living room Floor lamp", bright=90),
    "light.living_shelf": lamp("Living room Shelf", on=False, modes=["onoff"]),
    "light.hall": ("unavailable", {"friendly_name": "Hall"}),
    "switch.coffee": ("on", {"friendly_name": "Coffee maker"}),
    "switch.garage_relay": ("off", {"friendly_name": "Garage door opener"}),
    "input_boolean.guests": ("off", {"friendly_name": "Guests"}),
    "fan.bathroom": ("on", {"friendly_name": "Bathroom fan"}),
    "scene.evening": ("2026-12-13T18:00:00+00:00", {"friendly_name": "Evening", "entity_id": ["light.kitchen_ceiling"]}),
    "scene.leaving": ("unknown", {"friendly_name": "Leaving", "entity_id": ["lock.front_door", "light.hall"]}),
    "script.good_night": ("off", {"friendly_name": "Good night"}),
    "script.night_light": ("off", {"friendly_name": "Night light"}),
    "script.lock_up": ("off", {"friendly_name": "Lock the doors"}),
    "script.unread": ("off", {"friendly_name": "Vacuum"}),
    "button.restart": ("unknown", {"friendly_name": "Restart the router"}),
    "input_button.gate": ("unknown", {"friendly_name": "Gate"}),
    "input_number.volume": ("35", {"friendly_name": "Doorbell volume", "min": 0, "max": 100, "step": 5, "unit_of_measurement": "%"}),
    "number.target_soc": ("80", {"friendly_name": "Charge the car to", "min": 50, "max": 100, "step": 1, "unit_of_measurement": "%"}),
    "climate.living": ("heat", {"friendly_name": "Living room Heating", "current_temperature": 20.6, "temperature": 21.5,
                                "min_temp": 5, "max_temp": 30, "target_temp_step": 0.5, "hvac_action": "heating"}),
    "climate.bedroom": ("off", {"friendly_name": "Bedroom Heating", "current_temperature": 18.2, "temperature": None}),
    "sensor.outdoor": ("-3.42", {"friendly_name": "Outdoor", "unit_of_measurement": "°C", "device_class": "temperature"}),
    "sensor.humidity": ("41", {"friendly_name": "Humidity", "unit_of_measurement": "%", "device_class": "humidity"}),
    "sensor.washer": ("Rinsing", {"friendly_name": "Washing machine"}),
    "binary_sensor.back_door": ("on", {"friendly_name": "Back door", "device_class": "door"}),
    "cover.blinds": ("open", {"friendly_name": "Blinds", "device_class": "blind", "current_position": 60}),
    "cover.garage": ("closed", {"friendly_name": "Garage", "device_class": "garage"}),
    "lock.front_door": ("locked", {"friendly_name": "Front door"}),
    "lock.cellar": ("unlocked", {"friendly_name": "Cellar"}),
    "sensor.living": ("21.4", {"friendly_name": "Living room Temperature", "unit_of_measurement": "°C", "device_class": "temperature"}),
    "sensor.electricity": ("48210.4", {"friendly_name": "Electricity", "unit_of_measurement": "kWh", "device_class": "energy", "state_class": "total_increasing"}),
    "sensor.water": ("812.31", {"friendly_name": "Water", "unit_of_measurement": "m³", "device_class": "water", "state_class": "total"}),
    "sensor.unkept": ("5", {"friendly_name": "Not recorded", "unit_of_measurement": "kWh", "state_class": "total"}),
    "alarm_control_panel.house": ("armed_home", {"friendly_name": "House alarm"}),
    "binary_sensor.leak": ("unavailable", {"friendly_name": "Dishwasher leak", "device_class": "moisture"}),
}
AREAS = {"light.kitchen_ceiling": "Kitchen", "light.kitchen_window": "Kitchen", "light.kitchen_table": "Kitchen",
         "switch.coffee": "Kitchen", "light.living_floor": "Living room", "light.living_shelf": "Living room",
         "climate.living": "Living room", "light.hall": "Hall", "lock.front_door": "Hall"}
SCRIPTS = {     # unread isn't here: 404, as one made in YAML
    "good_night": {"sequence": [{"action": "light.turn_off", "target": {"entity_id": "light.kitchen_ceiling"}}]},
    "night_light": {"sequence": [{"action": "switch.turn_on", "target": {"entity_id": "switch.garage_relay"}}]},
    "lock_up": {"sequence": [{"action": "lock.lock", "target": {"entity_id": "lock.front_door"}}]},
}
# Statistics by day, oldest first, today's so far last, None: a day without any; the reading where they end, what it has
# counted since is in its state
SUMS = {"sensor.electricity": ([14.2, 11.8, None, 22.5, 9.1, 0, 6.3], 48209.0), "sensor.water": ([0.41, 0.38, 0.52, 0.2, 0.44, 0.61, 0.12], 812.28)}
ZONE = "Europe/Helsinki"
AUTOMATIONS = {}                # an automation's id attribute → its config


def light(eid):
    return {"type": "light", "entity": eid}


ROOMS = [
    {"id": "home", "name": "Home", "glyph": "house", "lights": [], "chips": [
        {"id": "h1", "entity": "sensor.living"}, {"id": "h2", "entity": "sensor.outdoor", "name": "Outside"},
        {"id": "h3", "entity": "lock.front_door"}, {"id": "h4", "entity": "lock.cellar"}, {"id": "h5", "entity": "binary_sensor.back_door"},
        {"id": "h6", "entity": "alarm_control_panel.house"}, {"id": "h7", "entity": "binary_sensor.leak"}], "sections": [
        {"id": "s1", "title": "Now", "view": "cards", "blocks": [
            {"id": "b1", "type": "lights", "name": "Kitchen", "entities": ["light.kitchen_ceiling", "light.kitchen_window", "light.kitchen_table"]},
            {"id": "b2", "type": "button", "entity": "scene.evening", "glyph": "moon"},
            {"id": "b3", "type": "climate", "entity": "climate.living"},
            {"id": "b4", "type": "sensor", "entity": "sensor.outdoor", "graph": True, "width": 2},
            {"id": "b5", "type": "lock", "entity": "lock.front_door"},
            {"id": "b6", "type": "cover", "entity": "cover.blinds"},
            {"id": "b7", "type": "switch", "entity": "switch.coffee", "glyph": "coffee"},
            {"id": "b8", "type": "slider", "entity": "number.target_soc", "glyph": "car", "width": "full"}]},
        {"id": "s2", "title": "Doors", "blocks": [
            {"id": "c1", "type": "lock", "entity": "lock.front_door"}, {"id": "c2", "type": "cover", "entity": "cover.garage"},
            {"id": "c3", "type": "cover", "entity": "cover.blinds"}, {"id": "c4", "type": "sensor", "entity": "binary_sensor.back_door"},
            {"id": "c5", "type": "switch", "entity": "switch.garage_relay"}]},
        {"id": "s3", "title": "The rest", "closed": True, "blocks": [{"id": "d1", "type": "button", "entity": "script.unread"}]}]},
    {"id": "kitchen", "name": "Kitchen", "glyph": "cooking-pot", "group": "Downstairs",
     "lights": [{"id": e} for e in ("light.kitchen_ceiling", "light.kitchen_window", "light.kitchen_table")]},
    {"id": "living", "name": "Living room", "glyph": "sofa", "group": "Downstairs",
     "lights": [{"id": "light.living_floor"}, {"id": "light.living_shelf"}], "sections": [
        {"id": "t1", "blocks": [{"id": "e1", "type": "lights"}, {"id": "e2", **light("light.living_floor")},
                                {"id": "e3", **light("light.kitchen_table")}]},
        {"id": "t2", "title": "Everything else", "blocks": [
            {"id": "f1", "type": "climate", "entity": "climate.living"}, {"id": "f2", "type": "climate", "entity": "climate.bedroom"},
            {"id": "f3", "type": "sensor", "entity": "sensor.outdoor", "graph": True}, {"id": "f4", "type": "sensor", "entity": "sensor.washer"},
            {"id": "f5", "type": "slider", "entity": "input_number.volume"}, {"id": "f6", "type": "button", "entity": "script.night_light"},
            {"id": "f7", "type": "switch", "entity": "fan.bathroom"}, {"id": "f8", "type": "switch", "entity": "switch.nowhere"},
            {"id": "f9", "type": "hologram", "entity": "hologram.one"}]}]},
    {"id": "hall", "name": "Hall", "glyph": "door-open", "group": "Downstairs", "lights": [{"id": "light.hall"}]},
    {"id": "energy", "name": "Energy", "glyph": "zap", "lights": [], "sections": [
        {"id": "u1", "view": "cards", "blocks": [
            {"id": "g1", "type": "sensor", "entity": "sensor.electricity", "days": True}, {"id": "g2", "type": "sensor", "entity": "sensor.water", "days": True},
            {"id": "g3", "type": "sensor", "entity": "sensor.living"},
            {"id": "g4", "type": "sensor", "entity": "sensor.electricity", "days": True, "width": 2}, {"id": "g5", "type": "sensor", "entity": "sensor.outdoor", "graph": True},
            {"id": "g6", "type": "sensor", "entity": "sensor.electricity", "days": True, "width": 3}]},
        {"id": "u2", "title": "As rows", "blocks": [{"id": "g7", "type": "sensor", "entity": "sensor.electricity", "days": True},
                                                    {"id": "g8", "type": "sensor", "entity": "sensor.outdoor", "graph": True}]}]},
    {"id": "study", "name": "Study", "glyph": "lamp-desk", "group": "Upstairs", "lights": []},
]


class House:
    def __init__(self, port=0):
        self.states = {e: {"state": s, "attributes": dict(a)} for e, (s, a) in copy.deepcopy(STATES).items()}
        self.calls, self.lock, self.watchers = [], threading.RLock(), []
        self.sums, self.zone, self.refuses = copy.deepcopy(SUMS), ZONE, set()      # refuses: the WebSocket's questions it won't answer
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.srv.daemon_threads, self.srv.house = True, self
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.srv.shutdown()
        self.srv.server_close()

    def state(self, eid):
        return {"entity_id": eid, **self.states[eid]}

    def service(self, domain, name, body):
        """Does the service to the states, and tells the watchers"""
        with self.lock:
            self.calls.append((f"{domain}.{name}", body))
            ids = body.get("entity_id")
            for eid in [ids] if isinstance(ids, str) else ids or []:
                s = self.states.get(eid)
                if not s:
                    continue
                a = s["attributes"]
                s["state"] = {"turn_on": "on", "turn_off": "off", "lock": "locked", "unlock": "unlocked",
                              "open_cover": "open", "close_cover": "closed"}.get(name, s["state"])
                if domain in ("scene", "script"):
                    s["state"] = "off" if domain == "script" else "unknown"
                if domain == "light":
                    self.lit(a, name, body)
                if name == "set_value":
                    s["state"] = str(body["value"])
                if name == "set_temperature":
                    a["temperature"] = body["temperature"]
                for watcher in self.watchers:
                    watcher(eid)

    @staticmethod
    def lit(a, name, body):
        if name == "turn_off":
            a.pop("brightness", None)
            return
        a["brightness"] = round(body.get("brightness_pct", a.get("brightness", 255) / 2.55) * 2.55)
        if "rgb_color" in body:
            a.update(rgb_color=body["rgb_color"], color_temp_kelvin=None)
        if "color_temp_kelvin" in body:
            a.update(color_temp_kelvin=body["color_temp_kelvin"], rgb_color=[255, 200, 140])

    def history(self, ids):
        """A day's wave for each number, every ten minutes"""
        now, out = time.time(), []
        for i, eid in enumerate(ids):
            try:
                mid = float(self.states[eid]["state"])
            except (KeyError, ValueError):
                continue
            rows = [{"state": f"{mid + 3 * math.sin(n / 18 + i):.2f}", "last_changed":
                     datetime.datetime.fromtimestamp(now - (144 - n) * 600, datetime.timezone.utc).isoformat()} for n in range(144)]
            rows[0]["entity_id"] = eid
            out.append(rows)
        return out


    def count(self, eid, reading):
        """A meter's new reading, told to the watchers"""
        with self.lock:
            self.states[eid]["state"] = str(reading)
            for watcher in self.watchers:
                watcher(eid)

    def statistics(self, msg):
        """recorder/statistics_during_period by day: a row for each day there is something of, days beginning in its zone"""
        tz = zoneinfo.ZoneInfo(self.zone)
        today, start, out = datetime.datetime.now(tz).date(), datetime.datetime.fromisoformat(msg["start_time"]), {}
        begins = lambda n: datetime.datetime.combine(today - datetime.timedelta(days=n), datetime.time(), tz)  # noqa: E731
        for eid in msg["statistic_ids"]:
            days, last = self.sums.get(eid, ([], 0))
            rows = [{"start": round(begins(n).timestamp() * 1000), "end": round(begins(n - 1).timestamp() * 1000),
                     "change": v, "state": last, "last_reset": None}
                    for n, v in zip(range(len(days) - 1, -1, -1), days) if v is not None and begins(n) >= start]
            if rows:
                out[eid] = rows
            elif eid in self.states:         # a mean's row says nothing of a sum
                out[eid] = [{"start": round(begins(0).timestamp() * 1000), "end": round(begins(-1).timestamp() * 1000), "change": None, "state": None}]
        return out

    def asked(self, msg):
        """A question's result on the WebSocket"""
        return {"get_config": lambda: {"time_zone": self.zone}, "recorder/statistics_during_period": lambda: self.statistics(msg),
                "recorder/list_statistic_ids": lambda: [{"statistic_id": e, "has_sum": True} for e in self.sums]}[msg["type"]]()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    @property
    def house(self):
        return self.server.house

    def answer(self, body, code=200):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def let_in(self):
        if self.headers.get("Authorization") == "Bearer " + TOKEN:
            return True
        self.answer({}, 401)
        return False

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/websocket":
            return self.websocket()
        if not self.let_in():
            return None
        parts = url.path.strip("/").split("/")
        if parts[1:] == ["states"]:
            return self.answer([self.house.state(e) for e in self.house.states])
        if parts[1] == "states" and parts[2] in self.house.states:
            return self.answer(self.house.state(parts[2]))
        if parts[1:3] == ["config", "script"] and parts[-1] in SCRIPTS:
            return self.answer(SCRIPTS[parts[-1]])
        if parts[1:3] == ["config", "automation"] and parts[-1] in AUTOMATIONS:
            return self.answer(AUTOMATIONS[parts[-1]])
        if parts[1] == "history":
            return self.answer(self.house.history(urllib.parse.parse_qs(url.query)["filter_entity_id"][0].split(",")))
        return self.answer({}, 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if not self.let_in():
            return None
        parts = self.path.strip("/").split("/")
        if parts[1] == "template":
            return self.answer(AREAS)
        self.house.service(parts[2], parts[3], body)
        return self.answer([])

    # The WebSocket: whole states first, then each changed one's whole state again ("a", as after a restart)

    def frame(self, msg):
        raw = json.dumps(msg).encode()
        n = len(raw)
        head = bytes([0x81, n]) if n < 126 else bytes([0x81, 126]) + n.to_bytes(2, "big") if n < 65536 else \
            bytes([0x81, 127]) + n.to_bytes(8, "big")
        with self.house.lock:
            self.wfile.write(head + raw)
            self.wfile.flush()

    def websocket(self):
        key = base64.b64encode(hashlib.sha1((self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest())
        self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + key + b"\r\n\r\n")
        self.close_connection, subs = True, {}
        self.frame({"type": "auth_required"})

        def tell(eid):
            for sub, ids in subs.items():
                if eid in ids:
                    self.frame({"id": sub, "type": "event", "event": {"a": {eid: self.short(eid)}}})
        self.house.watchers.append(tell)
        try:
            while True:
                b0, b1 = self.rfile.read(2)
                n = b1 & 0x7F
                n = int.from_bytes(self.rfile.read(2 if n == 126 else 8), "big") if n >= 126 else n
                mask = self.rfile.read(4)
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.rfile.read(n)))
                if b0 & 0x0F == 8:
                    return
                msg = json.loads(data)
                if msg["type"] == "auth":
                    self.frame({"type": "auth_ok" if msg["access_token"] == TOKEN else "auth_invalid"})
                elif msg["type"] == "ping":
                    self.frame({"id": msg["id"], "type": "pong"})
                elif msg["type"] in self.house.refuses:
                    self.frame({"id": msg["id"], "type": "result", "success": False, "error": {"message": "no"}})
                elif msg["type"] == "get_config" or msg["type"].startswith("recorder/"):
                    self.frame({"id": msg["id"], "type": "result", "success": True, "result": self.house.asked(msg)})
                elif msg["type"] == "subscribe_entities":
                    subs[msg["id"]] = msg["entity_ids"]
                    self.frame({"id": msg["id"], "type": "result", "success": True})
                    self.frame({"id": msg["id"], "type": "event", "event": {"a": {
                        e: self.short(e) for e in msg["entity_ids"] if e in self.house.states}}})
        except (ValueError, OSError):
            pass            # the window closed
        finally:
            self.house.watchers.remove(tell)

    def short(self, eid):
        s = self.house.states[eid]
        return {"s": s["state"], "a": s["attributes"]}


def fill(home, port):
    """home's files: the plugin's address and token, and the pages"""
    conf = Path(home) / ".config/nightdrive"
    (conf / "settings").mkdir(parents=True, exist_ok=True)
    (conf / "home-assistant").write_text(f"HA_URLS=http://127.0.0.1:{port}\nHA_TOKEN={TOKEN}\n")
    (conf / "settings/home.json").write_text(json.dumps({"rooms": ROOMS}))


def main():
    home, port = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 8899
    fill(home, port)
    # The token goes over plain http only on a home network (the plugin's network.py): this one is, in that home alone
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "home-assistant/lib"))
    import network
    net = network.current()
    if net:
        (Path(home) / ".config/nightdrive/home-assistant-networks").write_text(f"home\t{net.uuid}\t{net.mac}\tTest\n")
    with House(port) as h:
        print(f"http://127.0.0.1:{h.port}", flush=True)
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    main()
