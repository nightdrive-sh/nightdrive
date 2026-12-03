"""`nightdrive hub join` without an address and `hub find` (find.py), with a fake tailscale on PATH whose status lists
the tailnet's machines, and Hubs in memory (testhub.py) standing for the ones that answer on 8470.

    .github/ci/check.py --test config/hub/lib/find_test.py
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import testhub  # noqa: E402

FAKE_TAILSCALE = """#!/bin/sh
[ "$1 $2" = "status --json" ] || exit 2
[ -f "$FAKE_TS" ] || { echo "failed to connect to local tailscaled" >&2; exit 1; }
while IFS= read -r l; do printf '%s\\n' "$l"; done < "$FAKE_TS"
"""

TAILNET = "tail1234.ts.net"


def peer(host, online=True):
    return {"HostName": host, "DNSName": "%s.%s." % (host, TAILNET), "Online": online}


class FindTest(unittest.TestCase):
    def setUp(self):
        self.d = devices.Device("find")
        self.hubs = []
        bin_ = os.path.join(self.d.home, "bin")
        os.makedirs(bin_)
        tool = os.path.join(bin_, "tailscale")
        with open(tool, "w") as f:
            f.write(FAKE_TAILSCALE)
        os.chmod(tool, 0o755)
        self.ts = os.path.join(self.d.home, "ts.json")
        # Only the fake on PATH: the computer's own tailscale must not answer for the test
        self.d.env.update(PATH=bin_, FAKE_TS=self.ts)

    def tearDown(self):
        self.d.close()
        for h in self.hubs:
            h.stop()

    def tailnet(self, hub_on=(), off=()):
        """This machine (laptop) and the peers desk, nas, phone, each in hub_on with a Hub of its own; those in off
        are offline (and so not asked)."""
        urls = {}
        for host in hub_on:
            h = testhub.TestHub()
            self.hubs.append(h)
            urls["%s.%s" % (host, TAILNET)] = h.url
        st = {"BackendState": "Running", "Self": peer("laptop"),
              "Peer": {"key" + h: peer(h, h not in off) for h in ("desk", "nas", "phone")}}
        with open(self.ts, "w") as f:
            f.write(json.dumps(st) + "\n")
        self.d.env["NIGHTDRIVE_HUB_FIND_URLS"] = json.dumps(urls)
        return urls

    def find(self):
        return json.loads(self.d.run("find", "--json").stdout)

    def test_one_hub_found_and_joined(self):
        urls = self.tailnet(hub_on=["nas"])
        found = self.find()
        self.assertEqual([(h["host"], h["url"], h["server"]) for h in found],
                         [("nas", urls["nas." + TAILNET], self.hubs[0].mem.server_id)])
        self.d.add("home", "Task")
        r = self.d.run("join", input="\n")
        self.assertIn("Join the Hub on nas (%s)?" % urls["nas." + TAILNET], r.stdout)
        self.assertIn("Tasks: 2 sent", r.stdout)
        st = self.d.status()
        self.assertEqual((st["url"], st["state"]), (urls["nas." + TAILNET], "ok"))
        self.assertIn("Task", "".join(b.decode() for b in self.hubs[0].live().values()))

    def test_one_hub_declined(self):
        self.tailnet(hub_on=["nas"])
        r = self.d.run("join", input="n\n", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Nothing joined", r.stdout)
        self.assertFalse(self.d.status()["joined"])

    def test_none(self):
        self.tailnet()
        self.assertEqual(self.find(), [])
        r = self.d.run("join", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("No Hub in your tailnet: nightdrive hub setup", r.stderr)
        self.assertIn("No Hub in your tailnet", self.d.run("find", ok=False).stdout)
        self.assertFalse(self.d.status()["joined"])

    def test_two_listed_and_the_second_chosen(self):
        urls = self.tailnet(hub_on=["desk", "nas"])
        self.assertEqual([h["host"] for h in self.find()], ["desk", "nas"])
        r = self.d.run("join", input="2\n")
        self.assertIn("1  desk", r.stdout)
        self.assertIn("2  nas", r.stdout)
        self.assertEqual(self.d.status()["url"], urls["nas." + TAILNET])

    def test_two_and_no_choice(self):
        self.tailnet(hub_on=["desk", "nas"])
        r = self.d.run("join", input="", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertFalse(self.d.status()["joined"])

    def test_this_machine_first_and_offline_peers_not_asked(self):
        # The Hub on this computer comes first; nas is offline, so its Hub (still in memory) isn't asked
        self.tailnet(hub_on=["laptop", "nas"], off=["nas"])
        self.assertEqual([h["host"] for h in self.find()], ["laptop"])

    def test_tailscale_not_running(self):
        r = self.d.run("join", ok=False)       # no status file: tailscaled doesn't answer
        self.assertEqual(r.returncode, 1)
        self.assertIn("tailscaled", r.stderr)

    def test_an_address_still_joins_without_looking(self):
        h = testhub.TestHub()
        self.hubs.append(h)
        self.assertIn("Joined the Hub at %s" % h.url, self.d.run("join", h.url).stdout)


if __name__ == "__main__":
    unittest.main()
