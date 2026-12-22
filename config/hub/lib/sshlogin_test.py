"""The ssh login of `nightdrive hub setup USER@HOST …` (remote.Ssh.connect, #5760) against remotecase.py's fake machine:
a password asked on the terminal can be answered, a wrong one is said, and a login that fails or never comes ends in a
plain line, never in a traceback.

    .github/ci/check.py --test config/hub/lib/sshlogin_test.py
"""
import importlib.util
import os
import pty
import select
import signal
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import remote  # noqa: E402
from remotecase import RemoteCase  # noqa: E402

# As ssh: asks on /dev/tty whatever its stdin is, says a wrong password on stderr, and asks once per connection
PASSWORD = """#!/bin/sh
[ ! -e "$HOME/master" ] || exit 0
while :; do
    printf "me@server's password: " > /dev/tty
    read -r word < /dev/tty || exit 1
    [ "$word" != secret ] || { : > "$HOME/master"; exit 0; }
    echo "Permission denied, please try again." >&2
done
"""
# In ssh's own place: a child of the fake would outlive it and hold the test's pipes
HANGS = "#!/bin/sh\nexec /usr/bin/sleep 100\n"
DENIED = "#!/bin/sh\necho 'me@server: Permission denied (publickey).' >&2\nexit 255\n"


class LoginTest(RemoteCase):
    def login(self, script):
        path = os.path.join(self.d.home, "login")
        self.write(path, script)
        self.d.env["FAKE_SSH_LOGIN"] = path

    def typed(self, args, answers):
        """`hub ARGS` on a terminal of its own, each (question, answer) typed once the question shows: (code, output)."""
        pid, fd = pty.fork()
        if not pid:
            try:
                os.execve(sys.executable, [sys.executable, "-I", devices.CLI] + args, self.d.env)
            finally:
                os._exit(127)
        out, seen, end = "", 0, time.monotonic() + 50
        answers = list(answers)
        try:
            while time.monotonic() < end:
                if not select.select([fd], [], [], 1)[0]:
                    continue
                try:
                    data = os.read(fd, 4096)
                except OSError:         # EIO: the terminal's last process ended
                    break
                if not data:
                    break
                out += data.decode(errors="replace")
                while answers and (at := out.find(answers[0][0], seen)) >= 0:
                    seen = at + len(answers[0][0])
                    os.write(fd, answers.pop(0)[1].encode() + b"\n")
            else:
                os.kill(pid, signal.SIGKILL)
                self.fail("it waits still: " + out)
        finally:
            os.close(fd)
            code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        self.assertEqual(answers, [], out)
        return code, out.replace("\r\n", "\n")

    @unittest.skipUnless(importlib.util.find_spec("cryptography"), "needs python3-cryptography")
    def test_a_password_is_answered_and_rules_on_goes_on(self):
        open(self.serving, "w").close()
        self.d.run("join", self.hub.url)
        self.login(PASSWORD)
        os.symlink("/usr/bin/sed", os.path.join(self.rbin, "sed"))
        code, out = self.typed(["setup", "me@server", "rules", "on"], [
            ("password: ", "ls"), ("Permission denied, please try again.\nme@server's password: ".replace("\n", "\r\n"),
                                   "secret"), ("Go ahead? [Y/n] ", "n")])
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("Connecting to me@server… (approve the key in 1Password if it asks)"),
                        out.index("password: "))
        self.assertIn("Nothing changed on me@server.", out)

    def ends_in_a_line(self, line):
        open(self.serving, "w").close()
        self.d.run("join", self.hub.url)
        for args in ([], ["rules", "on"], ["rules", "off"], ["chat", "off"], ["ask", "off"]):
            with self.subTest(args):
                r = self.d.run("setup", "me@server", *args, ok=False)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertIn(line, r.stderr.splitlines()[-1])
                self.assertIn("ssh-copy-id", r.stderr.splitlines()[-1])
        self.assertEqual(os.listdir(self.rhome), [])

    def test_a_login_that_never_comes_ends_in_a_line(self):
        self.write(os.path.join(self.bin, "ssh"), HANGS)
        self.d.env["NIGHTDRIVE_HUB_SSH_WAIT"] = "1"
        self.ends_in_a_line("No ssh login to me@server in 1 s.")

    def test_a_refused_login_ends_in_a_line(self):
        self.login(DENIED)
        self.ends_in_a_line("Couldn't log in to me@server over ssh")

    def test_a_connection_that_ended_is_opened_again(self):
        up, log = os.path.join(self.d.home, "up"), os.path.join(self.d.home, "logins")
        self.write(os.path.join(self.bin, "ssh"), """#!/bin/sh
case "$*" in
    *"-O exit"*) exit 0 ;;
    *"-O check"*) [ -e "%s" ]; exit ;;
    *" true") : > "%s"; echo login >> "%s" ;;
esac
""" % (up, up, log))
        with mock.patch.dict(os.environ, PATH=self.bin):
            ssh = remote.Ssh("me@server")
            self.addCleanup(ssh.close)
            ssh.run("one")
            ssh.run("two")
            self.assertEqual(self.lines("logins"), ["login"])
            os.unlink(up)
            ssh.run("three")
            self.assertEqual(self.lines("logins"), ["login"] * 2)

    def test_a_command_without_an_answer_ends_in_a_line(self):
        wait, remote.RUN_WAIT = remote.RUN_WAIT, 0.2
        self.addCleanup(setattr, remote, "RUN_WAIT", wait)
        with self.assertRaisesRegex(remote.SshError, "me@server didn't answer"):
            remote.captured(["sleep", "30"], None, "me@server")


if __name__ == "__main__":
    unittest.main()
