#!/usr/bin/env python3
"""tailscale_status (#5549): devices named by their MagicDNS name as the top bar menu names them, other people's
devices with their owner, online ones first, --name keeping the matches, and the states that aren't connected."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status  # noqa: E402

ME = 11111111111111111       # 17 digits, as Tailscale's user ids are


def peer(dns, host, online, user=ME, **more):
    return {"DNSName": f"{dns}.tail0.ts.net.", "HostName": host, "TailscaleIPs": ["100.64.0.1", "fd7a::1"],
            "OS": "linux", "Online": online, "UserID": user, "LastSeen": "2026-12-13T14:00:46Z", **more}


RAW = {
    "BackendState": "Running",
    "Self": {"DNSName": "desk.tail0.ts.net.", "HostName": "localhost", "TailscaleIPs": ["100.64.0.9"], "UserID": ME},
    "CurrentTailnet": {"Name": "example.com"},
    "User": {str(ME): {"DisplayName": "Me"}, "22222222222222222": {"DisplayName": "Friend"}},
    "Peer": {
        "a": peer("phone", "iPhone", True, OS="iOS", Active=True, CurAddr="", Relay="hel"),
        "b": peer("server-renamed", "server", False),
        "c": peer("their-phone", "iPhone", True, user=22222222222222222),
        "d": peer("exit", "exit", True, ExitNode=True, Active=True, CurAddr="1.2.3.4:41641",
                  LastSeen="0001-01-01T00:00:00Z"),
    },
}


class Summary(unittest.TestCase):
    def test_devices(self):
        s = status.summary(RAW)
        self.assertEqual([d["name"] for d in s["devices"]], ["exit", "phone", "their-phone", "server-renamed"])
        self.assertEqual((s["online"], s["exit_node"], s["tailnet"]), (3, "exit", "example.com"))
        self.assertEqual(s["this_computer"]["name"], "desk", "the MagicDNS name, not the OS hostname")
        by = {d["name"]: d for d in s["devices"]}
        self.assertEqual(by["their-phone"]["owner"], "Friend")
        self.assertNotIn("owner", by["phone"])
        self.assertEqual((by["phone"]["connection"], by["exit"]["connection"]), ("relay hel", "direct"))
        self.assertEqual(by["server-renamed"]["last_seen"], "2026-12-13T14:00:46Z")
        self.assertNotIn("last_seen", by["phone"], "online: seen now")
        self.assertEqual(by["phone"]["ip"], "100.64.0.1")
        self.assertEqual(s["line"], "Tailscale is on: 3 of 4 devices online.")

    def test_name(self):
        s = status.summary(RAW, "PHONE")
        self.assertEqual([d["name"] for d in s["devices"]], ["phone", "their-phone"])
        self.assertIn("No device", status.summary(RAW, "tv")["line"])

    def test_off_and_logged_out(self):
        self.assertIn("off", status.summary(dict(RAW, BackendState="Stopped"))["line"])
        s = status.summary({"BackendState": "NeedsLogin"})
        self.assertTrue(s["needs_login"])
        self.assertIsNone(s["this_computer"])
        self.assertEqual(s["devices"], [])


if __name__ == "__main__":
    unittest.main()
