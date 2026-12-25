"""`nightdrive hub setup … rules ha on|off|update` (rules_ha_setup.py, #5735) against a fake machine whose sudo only logs, the
Hub in memory and a made-up Home Assistant: which address and token it takes, that the token is in no output, log, unit
or synced file, moving, off. And the service itself from the files it copies alone.

    .github/ci/check.py --test config/hub/rules/rules_ha_setup_test.py
"""
import base64
import contextlib
import http.server
import importlib.util
import io
import json
import os
import re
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
import rules_setup_test as base  # noqa: E402
import fakehome  # noqa: E402
import rules_ha_setup as ha_setup  # noqa: E402

LOOPBACK = ha_setup.LOOPBACK


def jwt(name):
    """A token of the right form, made up."""
    def part(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return ".".join((part({"alg": "HS256", "typ": "JWT"}), part({"iss": name}), (name + "x" * 43)[:43]))


GOOD, ADMIN = jwt("good"), jwt("admin")


class House(fakehome.FakeHome):
    """One that knows two users: ADMIN's token may read the config API."""


class Handler(fakehome.Handler):
    def allowed(self):
        self.server.token = GOOD if ADMIN not in self.headers.get("Authorization", "") else ADMIN
        return super().allowed()

    def config(self, *a):
        self.answer(*((404, {}) if self.server.token == ADMIN else (401, {})))


@unittest.skipUnless(shutil.which("git") and shutil.which("tar"), "needs git and tar")
@unittest.skipUnless(importlib.util.find_spec("cryptography"), "needs python3-cryptography")
class HaSetupTest(base.RulesSetupTest):
    # Only the fixture is that one's
    for _name in [n for n in dir(base.RulesSetupTest) if n.startswith("test_")]:
        locals()[_name] = None

    def setUp(self):
        super().setUp()
        root = self.home.parent
        for name, body in (("systemctl", '[ "$1" != --version ] || echo "systemd 252 (252)"'), ("systemd-creds", "true")):
            (root / "bin" / name).write_text(base.LOGGER % (name, body))
            (root / "bin" / name).chmod(0o755)
        self.house = House({"binary_sensor.door": {"state": "off", "attributes": {}}, "light.hall": {"state": "off"}})
        self.house.RequestHandlerClass = Handler
        self.addCleanup(self.house.stop)
        self.unit = root / "home.service"
        for p in (mock.patch.object(ha_setup, "UNIT", str(self.unit)),
                  mock.patch.object(ha_setup, "LOOPBACK", re.compile("(?!)")),      # the made-up one is at 127.0.0.1
                  mock.patch.object(ha_setup.getpass, "getpass", lambda q: self.token)):
            p.start()
            self.addCleanup(p.stop)
        self.token = GOOD
        self.urls(self.house.url)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, self.on())

    def urls(self, urls):
        """This computer's addresses of Home Assistant."""
        conf = Path(os.environ["XDG_CONFIG_HOME"]) / "nightdrive/home-assistant"
        conf.write_text('HA_URLS="%s"\nHA_TOKEN=%s\n' % (urls, GOOD))

    def ha(self, state="on", code=0, again=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            got = ha_setup.main("jari@hub", state, again, ssh=self.machine)
        said = out.getvalue()
        self.assertEqual(code, got, said)
        for t in (GOOD, ADMIN):
            for text in (said, self.log.read_text(), json.dumps(self.machine.commands), json.dumps(self.service())):
                self.assertNotIn(t, text)
        left = [str(p) for p in self.home.rglob("*") if p.is_file() and "xxxxxxxx" in p.read_text(errors="replace")]
        self.assertEqual([], left, "the token's file is gone")
        return said

    def test_on_then_off(self):
        puts = {}
        put = ha_setup.ask.put

        def note(ssh, path, text):
            puts[path.rsplit("/", 1)[1]] = text
            put(ssh, path, text)
        with mock.patch.object(ha_setup.ask, "put", note):
            said = self.ha()
        self.assertIn(self.house.url, said)
        text = puts["unit"]
        service = self.service()["ha"]["service"]
        for w in ("DynamicUser=yes", "LoadCredentialEncrypted=ha-token:" + ha_setup.CRED, "--service " + service,
                  "--ha " + self.house.url, "--hub-id " + self.hub.mem.server_id):
            self.assertIn(w, text)
        self.assertNotIn(GOOD, text)
        log = self.log.read_text()
        self.assertIn("sudo systemd-creds encrypt --name=ha-token", log)
        self.assertIn("sudo chown -R root:root " + ha_setup.CODE, log)
        self.assertFalse((self.home / ha_setup.STAGE).exists())

        self.assertEqual(1, base.rules_setup.off("jari@hub", ssh=self.machine), "Home Assistant's part first")
        self.assertEqual(0, self.on())
        self.assertEqual(service, self.service()["ha"]["service"], "rules on again keeps it")

        self.unit.write_text(text)
        self.log.write_text("")
        self.ha("update")
        self.assertNotIn("systemd-creds", self.log.read_text())
        self.assertEqual(service, self.service()["ha"]["service"])
        self.token = "nothing asked"
        self.ha()
        self.assertNotIn("systemd-creds", self.log.read_text())

        self.ha("off")
        self.assertIn("sudo rm -f %s %s" % (self.unit, ha_setup.CRED), self.log.read_text())
        self.assertNotIn("ha", self.service())
        self.assertTrue(self.service()["on"])

    def test_what_isnt_taken(self):
        for token, why in ((ADMIN, "is an administrator"), (jwt("wrong"), "doesn't take that token"),
                           ("short", "isn't a whole token"), (GOOD[:-9], "isn't a whole token"),
                           (GOOD.rpartition(".")[0], "isn't a whole token")):
            self.token = token
            self.assertIn(why, self.ha(code=1))
            self.assertNotIn("sudo", self.log.read_text())
            self.assertNotIn("ha", self.service())
        self.urls("http://10.255.255.1:8123 http://x;id")
        said = self.ha(code=1)
        self.assertIn("http://10.255.255.1:8123: plain http, only over the tailnet", said)
        self.assertNotIn(";id", json.dumps(self.machine.commands) + said)

    def test_why_it_was_refused(self):
        """Refused to the Hub: asked from here over the home network, which tells the user's limit from a bad token."""
        real = ha_setup.probe
        refuse = mock.patch.object(ha_setup, "probe", lambda ssh, py, what, *a: (
            {"token": "401", "admin": "401"} if what == "token" else real(ssh, py, what, *a)))
        home = mock.patch.object(ha_setup.ha_token.network, "is_home", lambda net: True)
        with refuse:
            self.assertIn("Either its user", self.ha(code=1), "not at home: nothing more is asked")
            with home:
                self.assertIn("The token is good", self.ha(code=1))
                self.token = jwt("wrong")
                self.assertIn("doesn't know that token", self.ha(code=1))

    def test_the_token_goes_only_to_home_assistant(self):
        """An old address that is something else's by now doesn't get it, whatever it answers; nor does an odd one crash."""
        heads = []

        class Printer(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                heads.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"<html>")

            def log_message(self, *a):
                pass
        web = http.server.HTTPServer(("127.0.0.1", 0), Printer)
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        odd = ["http://127.0.0.1:%d" % web.server_port, "http://127.0.0.1:81234", "http://127.0.0.1:9"]
        with mock.patch.object(ha_setup.ha_token.network, "is_home", lambda net: True):
            self.assertEqual(ha_setup.ha_token.EITHER, ha_setup.ha_token.refused(GOOD, odd))
            self.assertEqual([None], heads)
            self.assertEqual(ha_setup.ha_token.LOCAL_ONLY, ha_setup.ha_token.refused(GOOD, [*odd, self.house.url]))

    def test_localhost_there_is_anybodys(self):
        """This computer's localhost is another machine's port there: neither tried nor given the token."""
        self.token = GOOD
        with mock.patch.object(ha_setup, "LOOPBACK", LOOPBACK):
            self.assertIn("No address", self.ha(code=1))
            self.assertEqual(set(), self.house.asked)
            self.assertNotIn(self.house.url, json.dumps(self.machine.commands))

    def test_another_persons_is_left_alone(self):
        self.ha()
        theirs = ha_setup.unit("/usr/bin/python3", "https://other:8470", "another-hub", "0123456789abcdef", "https://ha")
        self.unit.write_text(theirs)
        self.log.write_text("")
        self.assertIn("another person's", self.ha(code=1))
        with mock.patch.object(base.rules_setup.remote, "confirm", lambda q: False):
            self.assertIn("Nothing changed", self.ha("off"))
        self.assertNotIn("sudo", self.log.read_text())
        self.assertIn("ha", self.service())

    def test_a_connection_lost_leaves_no_token(self):
        for name in ("probe", "put_there"):
            real = getattr(ha_setup, name)

            def lost(ssh, facts, *a, real=real, name=name):
                if name == "put_there" or a[0] == "token":
                    raise RuntimeError("the connection was lost")
                return real(ssh, facts, *a)
            with mock.patch.object(ha_setup, name, lost):
                self.assertIn("was lost", self.ha(code=1))      # ha() looks for the token's file
            self.assertNotIn("ha", self.service())

    def test_after_a_move_it_is_set_up_anew(self):
        self.ha()
        s = self.service()
        base.rules_setup.write_service(dict(s, service="0123456789abcdef",
                                            setup=dict(s["setup"], machine="third", where="jari@third")))
        self.assertIn("rules service first", self.ha(code=1).replace("'", "").replace("The ", ""))
        self.assertEqual(0, self.on())
        self.assertNotIn("ha", self.service(), "its token isn't on the new machine")

    def test_newer_code_is_a_command_for_the_user(self):
        self.ha()
        rs = base.rules_setup
        self.assertIsNone(rs.pending() or rs.ha_pending())
        s = self.service()
        rs.write_service(dict(s, ha=dict(s["ha"], code=1)))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(1, rs.run())
        self.assertEqual("nightdrive hub setup jari@hub rules ha update\n", out.getvalue())

    def test_the_service_runs_from_its_files_alone(self):
        self.ha()
        s, root = self.service(), Path(tempfile.mkdtemp(prefix="hub-home-"))
        self.addCleanup(shutil.rmtree, root, True)
        for f in ha_setup.FILES:
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(HERE.parents[2] / f, root / f)
        (root / "creds").mkdir()
        (root / "creds/ha-token").write_text(GOOD + "\n")
        rule = {"id": "r1", "hub": True, "on": "home_assistant.state", "created": 1, "if": [
            {"field": "entity", "op": "eq", "value": "binary_sensor.door"}], "do": [
            {"type": "tool", "tool": "home_assistant_set", "args": {"entity": "light.hall", "state": "on"}}]}
        (self.folder / "rules/a").mkdir(parents=True)
        (self.folder / "rules/a/r1.json").write_text(json.dumps(rule))
        self.assertTrue(base.rules_setup.sync_now())
        with open(root / "log", "w") as log:
            p = subprocess.Popen([sys.executable, "-I", str(root / "config/hub/rules/home.py"), "--hub", self.hub.url, "--hub-id",
                                  self.hub.mem.server_id, "--service", s["ha"]["service"], "--ha", self.house.url],
                                 env={"HOME": "/", "PATH": "/usr/bin:/bin", "CREDENTIALS_DIRECTORY": str(root / "creds")},
                                 stdout=log, stderr=log)
        try:
            end = time.monotonic() + 15
            while time.monotonic() < end and not self.house.calls:
                if self.house.subs:
                    time.sleep(0.2)
                    self.house.set("binary_sensor.door", "on" if self.house.states["binary_sensor.door"]["state"] == "off" else "off")
                time.sleep(0.05)
        finally:
            p.kill()
            p.wait()
        self.assertIn(("light.turn_on", {"entity_id": "light.hall"}), self.house.calls, (root / "log").read_text())


if __name__ == "__main__":
    unittest.main()
