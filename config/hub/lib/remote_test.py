"""`nightdrive hub setup USER@HOST` (remote.py) against remotecase.py's fake machine: what it checks, asks, copies
there with the real tar and runs, and where it stops.

    .github/ci/check.py --test config/hub/lib/remote_test.py
"""
import multiprocessing
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import remote  # noqa: E402
from remotecase import REMOTE_DNS, RemoteCase  # noqa: E402
from setup_test import status  # noqa: E402


class RemoteTest(RemoteCase):
    # The whole way

    def test_yes_copies_installs_sudos_and_joins(self):
        self.d.add("home", "Task")
        out = self.setup()
        self.assertIn("On me@server (server.tail1234.ts.net, %s), this will:" % os.path.join(self.rbin, "python3"),
                      out)
        # Which code, named before the question
        code = "  - copy the Hub's code to ~/.local/share/nightdrive/hub-src: Nightdrive Hub from %s (HUB_FROM, commit " \
            % os.path.realpath(self.checkout)
        self.assertIn(code, out)
        self.assertLess(out.index(code), out.index("Go ahead?"))
        self.assertIn("Joined the Hub at %s" % self.hub.url, out)
        self.assertTrue(self.d.status()["joined"])
        self.assertTrue(any(c == "tasks" for c, _ in self.hub.mem.files))
        # The code there without .git; the installer run with ssh -t from it; the root steps with sudo over ssh -t
        src = os.path.join(self.rhome, ".local/share/nightdrive/hub-src")
        self.assertEqual(sorted(os.listdir(src)), ["install-server.sh"])
        self.assertEqual(self.lines("installed"), ["--port 8470"])
        sudo = self.lines("sudo.log")
        self.assertEqual(sudo[0].split()[:2], ["loginctl", "enable-linger"])
        self.assertTrue(sudo[1].startswith("tailscale serve --bg --https=8470 unix:"), sudo)
        log = self.lines("ssh.log")
        self.assertEqual([ln.split(" ")[0] for ln in log], ["me@server"] * 5)
        self.assertEqual([ln.split(" ")[1] == "tty" for ln in log], [False, False, False, True, True])
        self.assertIn("install-server.sh --port 8470", log[3])

    def test_again_only_joins(self):
        self.setup()
        self.d.run("leave")
        out = self.setup(answer="")
        self.assertIn("The Hub runs on me@server already", out)
        self.assertEqual(len(self.lines("installed")), 1)
        self.assertTrue(self.d.status()["joined"])

    def test_no_changes_nothing(self):
        out = self.setup(answer="n\n")
        self.assertIn("Nothing changed on me@server", out)
        self.assert_untouched()

    def test_no_answer_changes_nothing(self):
        self.setup(answer="")
        self.assert_untouched()

    def test_port_and_owner_go_to_the_installer(self):
        self.setup("me@server", "--port", "9443", "--owner", "me@example.com")
        self.assertEqual(self.lines("installed"), ["--port 9443 --owner me@example.com"])
        self.assertIn("--https=9443", self.lines("sudo.log")[1])

    def test_tagged_takes_this_computers_login(self):
        st = status()
        st["Self"]["UserID"] = 7
        st["User"] = {"7": {"LoginName": "jari@example.com"}}
        self.status_here(st)
        self.status_there(status(dns=REMOTE_DNS, tags=["tag:server"]))
        self.setup()
        self.assertEqual(self.lines("installed"), ["--port 8470 --owner jari@example.com"])

    def test_ssh_config_host(self):
        self.setup("ssh:garage")
        self.assertTrue(all(ln.startswith("garage ") for ln in self.lines("ssh.log")))

    # Stops before anything changes

    def test_a_target_that_ssh_would_read_as_an_option(self):
        for target in ("-oProxyCommand=touch$IFS/tmp/x@y", "ssh:-oProxyCommand=x", "me@-oProxyCommand=x",
                       "ssh://-o@x", "me@server\x1b[2J", "me @server"):
            out = self.setup("--", target, code=2)
            self.assertIn("isn't an ssh login", out)
            self.assertNotIn("\x1b", out)
        self.assertEqual(self.lines("ssh.log"), [])

    def test_port_out_of_range(self):
        for port in ("0", "65536", "-1", "x"):
            self.assertIn("isn't a port", self.setup("me@server", "--port", port, code=2))
        self.assertEqual(self.lines("ssh.log"), [])

    def test_the_other_machines_words_printed_without_control_characters(self):
        self.status_there(status(dns="evil\x1b]0;x\x07.ts.net."))
        out = self.setup(code=1)
        self.assertIn("isn't a DNS name", out)
        self.assertNotIn("\x1b", out)
        self.assert_untouched()

    def test_unreachable(self):
        open(os.path.join(self.d.home, "down"), "w").close()
        out = self.setup(code=1)
        self.assertIn("ssh: connect to host me@server port 22: Connection refused\nCouldn't log in to me@server", out)
        self.assertEqual(self.lines("installed"), [])

    def test_fixes_there_and_here(self):
        os.unlink(os.path.join(self.rbin, "tailscale"))
        os.unlink(os.path.join(self.rbin, "systemctl"))
        self.status_here(status(certs=False))
        out = self.setup(code=1)
        lines = [ln for ln in out.splitlines() if ln.startswith("  - ")]
        self.assertEqual(len(lines), 3, out)
        self.assertIn("There: No systemd user services", lines[0])
        self.assertIn("There: Tailscale isn't installed: tailscale.com", lines[1])
        self.assertIn("On this computer: Your tailnet has no HTTPS certificates", lines[2])
        self.assert_untouched()

    def test_logged_out_there(self):
        self.status_there(status("NeedsLogin", dns="", certs=False))
        self.assertIn("There: Tailscale isn't logged in: sudo tailscale up", self.setup(code=1))
        self.assert_untouched()

    def test_not_linux(self):
        os.unlink(os.path.join(self.rbin, "uname"))       # a link to the real one: not written through
        self.write(os.path.join(self.rbin, "uname"), "#!/bin/sh\necho Darwin\n")
        os.unlink(os.path.join(self.rbin, "python3"))
        out = self.setup(code=1)
        self.assertIn("It isn't Linux (Darwin)", out)
        self.assertNotIn("Python", out)
        self.assert_untouched()

    # Stops after the yes

    def test_install_fails(self):
        self.d.env["FAKE_INSTALL_EXIT"] = "1"
        self.assertIn("install on me@server stopped", self.setup(code=1))
        self.assertEqual(self.lines("sudo.log"), [])
        self.assertFalse(self.d.status()["joined"])

    def test_serve_doesnt_answer(self):
        self.d.env.update(NIGHTDRIVE_HUB_SETUP_URL="http://127.0.0.1:9", NIGHTDRIVE_HUB_SETUP_WAIT="1")
        out = self.setup(code=1)
        self.assertIn("Waiting for http://127.0.0.1:9 to answer", out)
        self.assertIn("doesn't answer at http://127.0.0.1:9 yet", out)
        self.assertFalse(self.d.status()["joined"])


class SendTest(unittest.TestCase):
    def test_more_names_than_a_pipe_holds(self):
        """Over 256 KB of names, the biggest default pipe (16 KB pages): written to tar's pipe, they hung (#4555)."""
        class Here:
            def cmd(self, command):
                return ["sh", "-c", command]

        # In a process of its own with a time limit: the fault is a wait without an end
        with tempfile.TemporaryDirectory() as d:
            src, dest = os.path.join(d, "src"), os.path.join(d, "dest")
            os.mkdir(src)
            os.mkdir(dest)
            files = ["%04d-%s" % (i, "n" * 195) for i in range(2000)]
            for f in files:
                open(os.path.join(src, f), "w").close()
            p = multiprocessing.get_context("fork").Process(
                target=lambda: sys.exit(remote.send(Here(), src, files, "tar -xf - -C '%s'" % dest)))
            p.start()
            p.join(30)
            hung = p.is_alive()
            p.kill()
            p.join()
            self.assertFalse(hung, "send() waits for tar, which waits for a reader")
            self.assertEqual(p.exitcode, 0)
            self.assertEqual(sorted(os.listdir(dest)), files)


if __name__ == "__main__":
    unittest.main()
