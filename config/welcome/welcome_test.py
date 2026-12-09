#!/usr/bin/env python3
"""Welcome's list and steps (#4729): `.github/ci/check.py --test config/welcome/welcome_test.py`.
- Claude's access counts as done only once the server is registered, not when the level alone is written, and the
  commands AccessView runs for a level and for Off leave it done and not done.
- With CLAUDE_CONFIG_DIR set (another account), install, the row and remove all go by that dir's .claude.json and
  settings.json, and what install added in one account isn't taken away from another (#4918).
- An Ask: value is one shell word in a Done when test, whatever the user typed."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ND = REPO / "bin" / "nightdrive"

# Claude Code as far as the list and register.py use it: signed in, and `mcp add|remove -s user` in ~/.claude.json,
# or in $CLAUDE_CONFIG_DIR/.claude.json when that is set, as Claude Code itself does
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
f = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~"), ".claude.json")
a = sys.argv[1:]
if a[:2] == ["auth", "status"]:
    print('{"loggedIn": true}'); sys.exit(0)
try:
    d = json.load(open(f))
except (OSError, ValueError):
    d = {}
s = d.setdefault("mcpServers", {})
if a[:2] == ["mcp", "add"]:
    cmd = a[a.index("--") + 1:]
    s[a[4]] = {"type": "stdio", "command": cmd[0], "args": cmd[1:]}
elif a[:2] == ["mcp", "remove"]:
    s.pop(a[2], None)
else:
    sys.exit("fake claude: " + " ".join(a))
json.dump(d, open(f, "w"))
'''


# AccessView's commands, as it runs them: a level, and Off (remove, then whether a server called nightdrive stays)
LEVEL = '"$1" mcp access level "$2" && "$1" mcp install --yes'
OFF = ('"$1" mcp remove --yes || exit; "$1" mcp status --quick --json | python3 -Ic "import json, sys; '
       "sys.exit(json.load(sys.stdin).get('server') and 'Claude Code still has a server called nightdrive that "
       "Nightdrive did not add: claude mcp remove nightdrive -s user removes it.')\"")


class Home(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        claude = self.home / ".local/bin/claude"
        claude.parent.mkdir(parents=True)
        claude.write_text(FAKE_CLAUDE)
        claude.chmod(0o755)
        run = self.home / "run"
        run.mkdir(mode=0o700)
        self.env = {"HOME": str(self.home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                    "XDG_RUNTIME_DIR": str(run), "LANG": "C.UTF-8"}

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, *argv, check=True):
        out = subprocess.run([str(a) for a in argv], env=self.env, capture_output=True, text=True, timeout=60)
        if check:
            self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
        return out


class Access(Home):
    def access_done(self):
        rows = json.loads(self.run_("python3", "-I", HERE / "tasks").stdout)
        return next(r for r in rows if r["id"] == "claude-access")["done"]

    def test_level_alone_isnt_done(self):
        """The level is written before install, which may refuse: the row waits for the server too."""
        self.run_(ND, "mcp", "access", "level", "normal")
        self.assertFalse(self.access_done())

    def test_someone_elses_server_isnt_done(self):
        """Another server called nightdrive makes install refuse (register.py): the row isn't done over it."""
        (self.home / ".claude.json").write_text(json.dumps({"mcpServers": {"nightdrive": {"command": "/x/other"}}}))
        out = self.run_("bash", "-c", '"$1" mcp access level normal && "$1" mcp install --yes', "_", ND, check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertFalse(self.access_done())

    def test_normal_then_off(self):
        """AccessView's commands: a level turns the server on and the row done; Off takes them away again."""
        self.run_("bash", "-c", '"$1" mcp access level normal && "$1" mcp install --yes', "_", ND)
        self.assertTrue(self.access_done())
        self.run_(ND, "mcp", "remove", "--yes")
        status = json.loads(self.run_(ND, "mcp", "status", "--quick", "--json").stdout)
        self.assertIsNone(status["server"])
        self.assertFalse(status["allowed"])
        self.assertFalse(self.access_done())

    def test_off_with_nothing_installed(self):
        """Off before any level: remove has nothing to take away and doesn't fail."""
        self.run_("bash", "-c", OFF, "_", ND)
        self.assertFalse(self.access_done())

    def test_off_over_a_server_added_by_hand(self):
        """A server install didn't add stays after remove: Off fails with how to remove it, not as done."""
        self.run_(self.home / ".local/bin/claude", "mcp", "add", "-s", "user", "nightdrive", "--", ND, "mcp")
        self.run_("bash", "-c", LEVEL, "_", ND, "normal")
        out = self.run_("bash", "-c", OFF, "_", ND, check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("claude mcp remove nightdrive", out.stderr.strip().split("\n")[-1])

    def test_other_account(self):
        """With CLAUDE_CONFIG_DIR set, `claude mcp add` writes the account's own .claude.json: the row counts it done,
        a server the user added there by hand makes install refuse, and remove finds what install added."""
        conf = self.home / ".claude-work"
        conf.mkdir()
        self.env["CLAUDE_CONFIG_DIR"] = str(conf)
        self.run_("bash", "-c", LEVEL, "_", ND, "normal")
        self.assertIn("nightdrive", json.loads((conf / ".claude.json").read_text())["mcpServers"])
        self.assertFalse((self.home / ".claude.json").exists())
        self.assertIn("mcp__nightdrive__*", json.loads((conf / "settings.json").read_text())["permissions"]["allow"])
        self.assertFalse((self.home / ".claude/settings.json").exists())
        self.assertTrue(self.access_done())
        self.run_(ND, "mcp", "remove", "--yes")
        self.assertNotIn("nightdrive", json.loads((conf / ".claude.json").read_text())["mcpServers"])
        self.assertFalse(self.access_done())
        (conf / ".claude.json").write_text(json.dumps({"mcpServers": {"nightdrive": {"command": "/x/other"}}}))
        self.assertNotEqual(self.run_(ND, "mcp", "install", "--yes", check=False).returncode, 0)

    def test_remove_from_another_account(self):
        """What install added in the default account isn't taken away from another's session: remove refuses there and
        leaves the record, the server and the rule, and works in the default account after."""
        self.run_("bash", "-c", LEVEL, "_", ND, "normal")
        state = self.home / ".local/state/nightdrive/mcp-install.json"
        before = state.read_text()
        (self.home / ".claude-work").mkdir()
        env = dict(self.env)
        self.env["CLAUDE_CONFIG_DIR"] = str(self.home / ".claude-work")
        out = self.run_(ND, "mcp", "remove", "--yes", check=False)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("another Claude Code account", out.stderr + out.stdout)
        self.assertEqual(state.read_text(), before)
        self.assertIn("mcp__nightdrive__*", (self.home / ".claude/settings.json").read_text())
        self.env = env
        self.assertTrue(self.access_done())
        self.run_(ND, "mcp", "remove", "--yes")
        self.assertFalse(state.exists())
        self.assertFalse(self.access_done())


class AskValues(Home):
    def setUp(self):
        super().setUp()
        plugin = self.home / ".local/share/nightdrive/plugins/welcometest"
        plugin.mkdir(parents=True)
        (plugin / "steps.md").write_text(
            "## Account\n\nAsk: account | A name | personal\n\n"
            "## Folder\n\nDone when: mkdir -p ~/Mail/{account} && test -d ~/Mail/{account}\n\n"
            "## Config\n\nDone when: grep -qxF \"IMAPAccount \"{account} ~/.config/isyncrc\n")

    def done(self, pid, values):
        sheet = json.loads(self.run_("python3", "-I", HERE / "steps", pid, json.dumps(values)).stdout)
        return [s["done"] for s in sheet["steps"]]

    def test_value_with_a_space_is_one_word(self):
        """A name with a space makes one folder, and the test finds its line."""
        (self.home / ".config").mkdir()
        (self.home / ".config/isyncrc").write_text("IMAPAccount a b\n")
        self.assertEqual(self.done("welcometest", {"account": "a b"}), [None, True, True])
        self.assertEqual(sorted(os.listdir(self.home / "Mail")), ["a b"])
        self.assertEqual(self.done("welcometest", {"account": "a"})[2], False)

    def test_value_isnt_run(self):
        """A half-typed $( in a field is text, not a command run every few seconds."""
        self.done("welcometest", {"account": "$(touch ~/ran)"})
        self.assertFalse((self.home / "ran").exists())

    def test_mail_steps(self):
        """Mail's own steps.md: its isyncrc test finds an account whose name has a space."""
        (self.home / ".config").mkdir()
        (self.home / ".config/isyncrc").write_text("IMAPAccount My Gmail\nHost x\n")
        values = {"email": "you@example.com", "imap": "imap.example.com", "account": "My Gmail"}
        sheet = json.loads(self.run_("python3", "-I", HERE / "steps", "mail", json.dumps(values)).stdout)
        step = next(s for s in sheet["steps"] if s["edit"] == "~/.config/isyncrc")
        self.assertTrue(step["done"])


if __name__ == "__main__":
    unittest.main()
