"""Companion's entry in tailscale serve (tailserve.py): set on the port, the old Unix socket's moved once, Tailscale's
refusals in words of what to do. A fake `tailscale` keeps the serve config in memory.
"""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tailserve  # noqa: E402

HOST = "box.tail0000.ts.net"
FERRY = {"/ferry": {"Proxy": "http://127.0.0.1:47270"}}
ROOT_ONLY = ("sending serve config: 401 Unauthorized: must be root, or be an operator and able to run 'sudo tailscale' "
             "to serve a path or Unix socket")


class FakeTailscale:
    """tailscale serve as an operator sees it: a config with a Unix socket in it is root's to change (#4443)."""

    def __init__(self, companion=None, other_unix=False):
        self.web = {f"{HOST}:443": {"Handlers": dict(FERRY)}}
        if companion:
            self.web[f"{HOST}:8443"] = {"Handlers": {"/": {"Proxy": companion}}}
        if other_unix:
            self.web[f"{HOST}:8470"] = {"Handlers": {"/": {"Proxy": "unix:/run/hub.sock"}}}
        self.calls = []

    def run(self, argv, **_):
        assert argv[:2] == ["tailscale", "serve"], argv
        args = argv[2:]
        self.calls.append(args)
        if args == ["status", "--json"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"Web": self.web}), "")
        port = next(a.split("=")[1] for a in args if a.startswith("--https="))
        new = {k: v for k, v in self.web.items() if k != f"{HOST}:{port}"}
        if args[-1] != "off":
            if f"{HOST}:{port}" in self.web:
                return subprocess.CompletedProcess(argv, 1, "", "already serving")
            new[f"{HOST}:{port}"] = {"Handlers": {"/": {"Proxy": args[-1]}}}
        if any(h["Proxy"].startswith("unix:") for c in new.values() for h in c["Handlers"].values()):
            return subprocess.CompletedProcess(argv, 1, "", ROOT_ONLY)
        self.web = new
        return subprocess.CompletedProcess(argv, 0, "", "")

    def companion(self):
        return ((self.web.get(f"{HOST}:8443") or {}).get("Handlers") or {}).get("/", {}).get("Proxy")


class TailserveTest(unittest.TestCase):
    def fake(self, **kw):
        ts = FakeTailscale(**kw)
        patch = mock.patch.object(tailserve.subprocess, "run", side_effect=ts.run)
        patch.start()
        self.addCleanup(patch.stop)
        return ts

    def test_target_is_loopback_tcp(self):
        self.assertEqual(tailserve.TARGET, "http://127.0.0.1:8747")
        self.assertFalse(tailserve.TARGET.startswith("unix:"))

    def test_on_sets_the_port(self):
        ts = self.fake()
        self.assertIsNone(tailserve.on())
        self.assertEqual(ts.companion(), tailserve.TARGET)
        self.assertEqual(ts.web[f"{HOST}:443"]["Handlers"], FERRY)      # Ferry's left as it was

    def test_on_again_asks_nothing(self):
        ts = self.fake(companion=tailserve.TARGET)
        self.assertIsNone(tailserve.on())
        self.assertEqual(ts.calls, [["status", "--json"]])

    def test_old_socket_moved_without_root(self):
        ts = self.fake(companion=tailserve.OLD_TARGET)
        self.assertFalse(tailserve.migrate())
        self.assertEqual(ts.companion(), tailserve.TARGET)
        # and after it an operator may change serve: Ferry's own entry, for one
        self.assertEqual(ts.run(["tailscale", "serve", "--bg", "--https=9443", "http://127.0.0.1:1"]).returncode, 0)

    def test_old_socket_kept_when_root_is_needed(self):
        # another Unix socket in serve (a Hub on this machine): Tailscale refuses even removing ours
        ts = self.fake(companion=tailserve.OLD_TARGET, other_unix=True)
        with mock.patch("builtins.print") as said:
            self.assertTrue(tailserve.migrate())       # the server answers on the old socket too
        self.assertEqual(ts.companion(), tailserve.OLD_TARGET)
        self.assertIn("sudo tailscale serve --https=8443 off", said.call_args[0][0])

    def test_migrate_leaves_alone_what_isnt_its(self):
        for now in (None, tailserve.TARGET, "http://127.0.0.1:9999"):
            with self.subTest(now=now):
                ts = self.fake(companion=now)
                self.assertFalse(tailserve.migrate())
                self.assertEqual(ts.calls, [["status", "--json"]])
                self.assertEqual(ts.companion(), now)

    def test_someone_elses_entry_isnt_removed(self):
        ts = self.fake(companion="http://127.0.0.1:9999")
        self.assertIn("already serving", tailserve.on())
        self.assertEqual(ts.companion(), "http://127.0.0.1:9999")

    def test_refusals_in_words(self):
        self.assertIn("sudo tailscale serve --https=8443 off", tailserve.explain(ROOT_ONLY))
        self.assertIn("--operator=$USER", tailserve.explain("Access denied: serve config write access denied"))
        self.assertIn("didn't start: boom", tailserve.explain("boom"))

    def test_no_tailscale(self):
        with mock.patch.object(tailserve.subprocess, "run", side_effect=FileNotFoundError("tailscale")):
            self.assertIsNone(tailserve.target())
            self.assertFalse(tailserve.migrate())


if __name__ == "__main__":
    unittest.main()
