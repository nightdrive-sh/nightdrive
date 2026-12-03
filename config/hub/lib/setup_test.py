"""`nightdrive hub setup` (setup.py) with a fake tailscale on PATH, a fake nightdrive-hub checkout in HUB_FROM whose
install-server.sh only notes that it ran, and the Hub in memory standing for the one tailscale serve would answer.

    .github/ci/check.py --test config/hub/lib/setup_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import testhub  # noqa: E402

FAKE_TAILSCALE = """#!/bin/sh
# tailscale status --json prints the test's file; no file: tailscaled isn't running
[ "$1 $2" = "status --json" ] || exit 2
[ -f "$FAKE_TS" ] || { echo "failed to connect to local tailscaled" >&2; exit 1; }
while IFS= read -r l; do printf '%s\\n' "$l"; done < "$FAKE_TS"
"""

FAKE_INSTALL = """#!/bin/sh
echo "== fake install-server.sh $*"
echo "$*" >> "$FAKE_MARK"
[ "${FAKE_INSTALL_EXIT:-0}" != 0 ] || : > "$FAKE_SERVING"
exit "${FAKE_INSTALL_EXIT:-0}"
"""


def status(state="Running", dns="desk.tail1234.ts.net.", certs=True, tags=None):
    me = {"DNSName": dns}
    if tags:
        me["Tags"] = tags
    return {"BackendState": state, "Self": me, "CertDomains": [dns.rstrip(".")] if certs else None}


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.hub = testhub.TestHub()
        self.d = devices.Device("setup")
        self.bin = os.path.join(self.d.home, "bin")
        os.makedirs(self.bin)
        bash = shutil.which("bash")
        os.symlink(bash, os.path.join(self.bin, "bash"))
        self.checkout = os.path.join(self.d.home, "nightdrive-hub")
        os.makedirs(self.checkout)
        self.write(os.path.join(self.checkout, "install-server.sh"), FAKE_INSTALL)
        self.mark = os.path.join(self.d.home, "installed")
        self.ts = os.path.join(self.d.home, "ts.json")
        # The Hub answers as tailscale serve does: 502 until install-server.sh has set it up
        self.serving = os.path.join(self.d.home, "serving")
        handler, get = self.hub.handler, self.hub.handler.do_GET
        handler.do_GET = lambda h: get(h) if os.path.exists(self.serving) else h.send(502)
        # Only the fakes on PATH: the computer's own tailscale must not answer for the test
        self.d.env.update(PATH=self.bin, FAKE_TS=self.ts, FAKE_MARK=self.mark, FAKE_SERVING=self.serving, HUB_FROM=self.checkout,
                          NIGHTDRIVE_HUB_SETUP_URL=self.hub.url)

    def tearDown(self):
        self.d.close()
        self.hub.stop()

    def write(self, path, text, mode=0o755):
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def tailscale(self, st=None):
        """The fake tailscale on PATH; st: what its status says (None: tailscaled not running)."""
        self.write(os.path.join(self.bin, "tailscale"), FAKE_TAILSCALE)
        if st is not None:
            with open(self.ts, "w") as f:
                f.write(json.dumps(st) + "\n")     # the fake reads whole lines

    def setup(self, *args, code=0):
        r = self.d.run("setup", "here", *args, ok=False)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def installs(self):
        try:
            with open(self.mark) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def assert_stopped_with(self, *fixes):
        out = self.setup(code=1)
        lines = [ln for ln in out.splitlines() if ln.startswith("  - ")]
        self.assertEqual(len(lines), len(fixes), out)
        for line, fix in zip(lines, fixes):
            self.assertIn(fix, line)
        self.assertIn("setup here again", out)
        self.assertEqual(self.installs(), [])
        self.assertFalse(self.d.status()["joined"])

    # Tailscale not ready: each fix in a line, nothing installed

    def test_tailscale_missing(self):
        self.assert_stopped_with("sudo dnf install tailscale")

    def test_tailscaled_not_running(self):
        self.tailscale(None)
        self.assert_stopped_with("sudo systemctl enable --now tailscaled")

    def test_logged_out(self):
        self.tailscale(status("NeedsLogin", dns="", certs=False))
        self.assert_stopped_with("sudo tailscale up")

    def test_no_https(self):
        self.tailscale(status(certs=False))
        self.assert_stopped_with("HTTPS Certificates at https://login.tailscale.com/admin/dns")

    def test_no_magicdns_nor_https(self):
        self.tailscale(status(dns="", certs=False))
        self.assert_stopped_with("MagicDNS", "HTTPS Certificates")

    def test_tagged_needs_an_owner(self):
        self.tailscale(status(tags=["tag:server"]))
        self.d.env["NIGHTDRIVE_HUB_SETUP_URL"] = "http://127.0.0.1:9"      # nothing answers yet
        self.assertIn("--owner you@example.com", self.setup(code=1))
        self.assertEqual(self.installs(), [])
        self.setup("--owner", "me@example.com", code=1)                    # installs; nothing answers still
        self.assertEqual(self.installs(), ["--port 8470 --owner me@example.com"])

    # All in place

    def test_all_in_place_installs_joins_and_again_does_nothing(self):
        self.tailscale(status())
        self.d.add("home", "Task")
        out = self.setup()
        self.assertIn("fake install-server.sh --port 8470", out)
        self.assertIn("Joined the Hub at %s" % self.hub.url, out)
        st = self.d.status()
        self.assertEqual((st["joined"], st["url"], st["state"]), (True, self.hub.url, "ok"))
        self.assertTrue(any(c == "tasks" for c, _ in self.hub.mem.files))     # the task went to the Hub
        out = self.setup()
        self.assertIn("Already set up", out)
        self.assertEqual(self.installs(), ["--port 8470"])             # not run again

    def test_port_given(self):
        self.tailscale(status())
        self.setup("--port", "9443")
        self.assertEqual(self.installs(), ["--port 9443"])

    def test_hub_already_serving_is_only_joined(self):
        self.tailscale(status())
        out = self.setup()
        self.d.run("leave")
        out = self.setup()
        self.assertIn("The Hub runs here already", out)
        self.assertEqual(len(self.installs()), 1)
        self.assertTrue(self.d.status()["joined"])

    def test_serve_still_needs_sudo(self):
        # install-server.sh ends well when it printed tailscale serve's sudo line: nothing answers until it is run
        self.tailscale(status())
        self.d.env["NIGHTDRIVE_HUB_SETUP_URL"] = "http://127.0.0.1:9"
        self.assertIn("run the sudo line above", self.setup(code=1))
        self.assertFalse(self.d.status()["joined"])

    def test_install_fails(self):
        self.tailscale(status())
        self.d.env.update(FAKE_INSTALL_EXIT="1", NIGHTDRIVE_HUB_SETUP_URL="http://127.0.0.1:9")
        self.assertIn("install stopped", self.setup(code=1))
        self.assertFalse(self.d.status()["joined"])

    def test_hub_from_not_a_checkout(self):
        self.tailscale(status())
        self.d.env.update(HUB_FROM=tempfile.mkdtemp(dir=self.d.home), NIGHTDRIVE_HUB_SETUP_URL="http://127.0.0.1:9")
        self.assertIn("has no install-server.sh", self.setup(code=1))

    # Where it goes

    def test_without_a_terminal_it_says_the_choices(self):
        r = self.d.run("setup", ok=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("nightdrive hub setup here", r.stderr)

    def test_a_url_joins(self):
        open(self.serving, "w").close()
        out = self.d.run("setup", self.hub.url + "/").stdout
        self.assertIn("Joined the Hub at %s" % self.hub.url, out)
        self.assertEqual(self.installs(), [])


if __name__ == "__main__":
    unittest.main()
