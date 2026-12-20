"""A stand-in Home Assistant on 127.0.0.1 for the tests of Claude's script, automation and service tools
(config_tools_test.py, #5553): its REST API's states, services and template, and the config API's scripts and
automations, which reload after each write as Home Assistant's do. Nothing is sent anywhere else.

    ha = FakeHA({"vacuum.robot": {"state": "docked", "attributes": {...}}})
    ha.url, ha.token          what the config gives the client
    ha.scripts, ha.automations   the configs written, by id
    ha.calls                  the services called, [(domain.service, data)]
    ha.history                each entity's past states, {id: [(ISO time, state)]}, oldest first (/api/history)
    ha.time_zone              /api/config's
"""
import http.server
import json
import re
import datetime
import threading
from urllib.parse import parse_qs, unquote, urlsplit

TOKEN = "fake-token"   # not a secret: only this stand-in takes it


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_") or "unnamed"


class FakeHA(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, entities=None, scripts=None, automations=None, responses=None, history=None,
                 time_zone="Europe/Helsinki"):
        self.history, self.time_zone = dict(history or {}), time_zone
        self.devices = {k: dict(v) for k, v in (entities or {}).items()}
        self.scripts = dict(scripts or {})
        self.automations = dict(automations or {})
        self.responses = dict(responses or {})   # domain.service → the data a service answers with
        self.calls, self.token, self.lock = [], TOKEN, threading.Lock()
        self.reload()
        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    def reload(self):
        """The script.* and automation.* entities from the configs, as Home Assistant's reload makes them"""
        states = {k: v for k, v in self.devices.items() if not k.startswith(("script.", "automation."))}
        for key, cfg in self.scripts.items():
            states["script." + key] = {"state": "off", "attributes": {"friendly_name": cfg.get("alias") or key}}
        for key, cfg in self.automations.items():
            states["automation." + slug(cfg.get("alias") or key)] = {
                "state": "off" if cfg.get("initial_state") is False else "on",
                "attributes": {"friendly_name": cfg.get("alias") or key, "id": key}}
        self.states = states

    def state(self, eid):
        s = self.states.get(eid)
        return {"entity_id": eid, **s} if s else None

    def stop(self):
        self.shutdown()
        self.server_close()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, code, body):
        raw = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain" if isinstance(body, str) else "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        if self.headers.get("Authorization") != "Bearer " + self.server.token:
            self.answer(401, {"message": "Unauthorized"})
            return False
        return True

    def body(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        return json.loads(raw) if raw else None

    def route(self, method):
        if not self.allowed():
            return
        url = urlsplit(self.path)
        p, ha = url.path, self.server
        body = self.body() if method == "POST" else None
        with ha.lock:
            if p == "/api/":
                return self.answer(200, {"message": "API running."})
            if p == "/api/states" and method == "GET":
                return self.answer(200, [ha.state(e) for e in ha.states])
            if p.startswith("/api/states/") and method == "GET":
                s = ha.state(unquote(p[len("/api/states/"):]))
                return self.answer(200, s) if s else self.answer(404, {"message": "Entity not found."})
            if p == "/api/config" and method == "GET":
                return self.answer(200, {"time_zone": ha.time_zone, "version": "2026.12.0"})
            if p.startswith("/api/history/period/") and method == "GET":
                return self.history(unquote(p[len("/api/history/period/"):]), parse_qs(url.query))
            if p == "/api/template" and method == "POST":
                return self.answer(200, "{}" if "tojson" in body.get("template", "") else "")
            m = re.fullmatch(r"/api/config/(script|automation)/config/([^/]+)", p)
            if m:
                return self.config(method, m.group(1), unquote(m.group(2)), body)
            m = re.fullmatch(r"/api/services/([a-z0-9_]+)/([a-z0-9_]+)", p)
            if m and method == "POST":
                return self.service(f"{m.group(1)}.{m.group(2)}", body or {}, "return_response" in url.query)
        self.answer(404, {"message": "Not found"})

    def config(self, method, kind, key, body):
        ha = self.server
        store = ha.scripts if kind == "script" else ha.automations
        if method == "GET":
            return self.answer(200, store[key]) if key in store else self.answer(404, {"message": "Resource not found"})
        if method == "DELETE":
            if key not in store:
                return self.answer(404, {"message": "Resource not found"})
            del store[key]
            ha.reload()
            return self.answer(200, {"result": "ok"})
        need = ("sequence",) if kind == "script" else ("triggers", "actions")
        missing = [k for k in need if not isinstance(body, dict) or not (body.get(k) or body.get(k.rstrip("s"))
                                                                         or "use_blueprint" in body)]
        if missing:
            return self.answer(400, {"message": f"Message malformed: required key not provided @ data['{missing[0]}']"})
        store[key] = body if kind == "script" else {"id": key, **body}
        ha.reload()
        self.answer(200, {"result": "ok"})

    def history(self, start, query):
        """As Home Assistant's minimal_response answers: the state at start first (its time start's), then each
        change until end_time, one list per entity"""
        at = datetime.datetime.fromisoformat
        start, end = at(start), at(query["end_time"][0])
        out = []
        for eid in query["filter_entity_id"][0].split(","):
            rows = [(at(t), st) for t, st in self.server.history.get(eid, [])]
            before = [st for t, st in rows if t <= start]
            got = [{"entity_id": eid, "state": before[-1], "last_changed": start.isoformat()}] if before else []
            got += [{"state": st, "last_changed": t.isoformat()} for t, st in rows if start < t <= end]
            if got:
                out.append(got)
        self.answer(200, out)

    def service(self, name, data, respond):
        ha = self.server
        if name in ha.responses and not respond:
            return self.answer(400, "Service call requires responses but caller did not ask for responses")
        ha.calls.append((name, data))
        ids = data.get("entity_id")
        ids = [ids] if isinstance(ids, str) else ids if isinstance(ids, list) else []
        changed = [ha.state(i) for i in ids if ha.state(i)]
        if respond:
            return self.answer(200, {"changed_states": changed, "service_response": ha.responses.get(name)})
        self.answer(200, changed)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_DELETE(self):
        self.route("DELETE")
