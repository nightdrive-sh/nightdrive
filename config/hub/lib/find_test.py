"""`nightdrive hub join` without an address and `hub find` (find.py), with a fake tailscale on PATH whose status lists
the tailnet's machines and their owners, and Hubs in memory (testhub.py) standing for the ones that answer on 8470.
Only the person's own machines are offered, with No as the default (#4348).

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
ME, BOB, TAGGED = 7, 8, 9
USERS = {"7": {"ID": 7, "LoginName": "me@example.com"}, "8": {"ID": 8, "LoginName": "bob@example.com"},
         "9": {"ID": 9, "LoginName": "tagged-devices"}}


def peer(host, online=True, user=ME):
    p = {"HostName": host, "DNSName": "%s.%s." % (host, TAILNET), "Online": online, "UserID": user}
    if user == TAGGED:
        p["Tags"] = ["tag:server"]
    return p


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

    def tailnet(self, hub_on=(), off=(), users=None):
        """This machine (laptop) and the peers desk, nas, phone, each in hub_on with a Hub of its own; those in off
        are offline (and so not asked). users: {host: UserID} for peers that aren't this person's (ME)."""
        urls = {}
        for host in hub_on:
            h = testhub.TestHub()
            self.hubs.append(h)
            urls["%s.%s" % (host, TAILNET)] = h.url
        users = users or {}
        st = {"BackendState": "Running", "Self": peer("laptop"), "User": USERS,
              "Peer": {"key" + h: peer(h, h not in off, users.get(h, ME)) for h in ("desk", "nas", "phone")}}
        with open(self.ts, "w") as f:
            f.write(json.dumps(st) + "\n")
        self.d.env["NIGHTDRIVE_HUB_FIND_URLS"] = json.dumps(urls)
        return urls

    def find(self):
        return json.loads(self.d.run("find", "--json").stdout)

    def test_one_hub_found_and_joined(self):
        urls = self.tailnet(hub_on=["nas"])
        found = self.find()
        self.assertEqual([(h["host"], h["url"], h["server"], h["owner"], h["mine"]) for h in found],
                         [("nas", urls["nas." + TAILNET], self.hubs[0].mem.server_id, "me@example.com", True)])
        self.d.add("home", "Task")
        r = self.d.run("join", input="y\n")
        self.assertIn("Join the Hub on nas (%s), owned by you (me@example.com)? [y/N]" % urls["nas." + TAILNET],
                      r.stdout)
        self.assertIn("Tasks: 2 sent", r.stdout)
        st = self.d.status()
        self.assertEqual((st["url"], st["state"]), (urls["nas." + TAILNET], "ok"))
        self.assertIn("Task", "".join(b.decode() for b in self.hubs[0].live().values()))

    def test_one_hub_declined_and_no_is_the_default(self):
        self.tailnet(hub_on=["nas"])
        for answer in ("n\n", "\n", ""):
            r = self.d.run("join", input=answer, ok=False)
            self.assertEqual(r.returncode, 1)
            self.assertIn("Nothing joined", r.stdout)
            self.assertFalse(self.d.status()["joined"])

    def test_another_persons_hub_is_shown_but_not_offered(self):
        # A node shared in from another tailnet, or another user's in this one, answering as a Hub (#4348)
        urls = self.tailnet(hub_on=["desk"], users={"desk": BOB})
        self.assertEqual([(h["owner"], h["mine"]) for h in self.find()], [("bob@example.com", False)])
        self.assertIn("owned by bob@example.com, not you", self.d.run("find").stdout)
        r = self.d.run("join", input="y\n", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("desk (%s), owned by bob@example.com, not you" % urls["desk." + TAILNET], r.stderr)
        self.assertIn("No Hub of yours in your tailnet", r.stderr)
        self.assertFalse(self.d.status()["joined"])
        # By its address it is the person's choice: joined, with a warning that names the owner
        r = self.d.run("join", urls["desk." + TAILNET])
        self.assertIn("desk is owned by bob@example.com, not you", r.stderr)
        self.assertTrue(self.d.status()["joined"])

    def test_a_tagged_machine_is_not_offered_and_only_yours_are_listed(self):
        urls = self.tailnet(hub_on=["desk", "nas"], users={"desk": TAGGED})
        r = self.d.run("join", input="y\n")
        self.assertIn("owned by tagged tag:server, not you", r.stderr)
        self.assertIn("Join the Hub on nas", r.stdout)        # one of the person's own: the one-Hub question
        self.assertEqual(self.d.status()["url"], urls["nas." + TAILNET])

    def test_the_same_id_on_two_machines_lists_both(self):
        # A peer echoing the real Hub's id must not hide it: both listed, each naming the other
        urls = self.tailnet(hub_on=["desk", "nas"], users={"nas": BOB})
        self.hubs[1].mem.server_id = self.hubs[0].mem.server_id
        found = self.find()
        self.assertEqual([(h["host"], h.get("same_as")) for h in found], [("desk", ["nas"]), ("nas", ["desk"])])
        r = self.d.run("join", input="y\n")
        self.assertIn("nas (%s), owned by bob@example.com, not you; the same id as desk" % urls["nas." + TAILNET],
                      r.stderr)
        self.assertEqual(self.d.status()["url"], urls["desk." + TAILNET])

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
