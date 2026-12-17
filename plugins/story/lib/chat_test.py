#!/usr/bin/env python3
"""A story's Claude (chat.py, #4117): run with `.github/ci/check.py --test plugins/story/lib/chat_test.py`. A new story
gets its .claude/CLAUDE.md, which points at the overview and the characters and stays out of the tree; it is never
written over; `story chat` becomes `tasks chat` with the story's key, and its say with the story's folder, name and
rules; the window's prefs keep the pane shown or hidden."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = tempfile.TemporaryDirectory()
ENV = dict(os.environ, STORIES_DIR=str(Path(TMP.name) / "Stories"), XDG_STATE_HOME=str(Path(TMP.name) / "state"),
           XDG_CONFIG_HOME=str(Path(TMP.name) / "config"), NIGHTDRIVE_TASKS_DIR=str(Path(TMP.name) / "tasks"),
           NIGHTDRIVE_TASKS_NO_SIGNALS="1")
os.environ.update({k: ENV[k] for k in ("STORIES_DIR", "XDG_STATE_HOME", "XDG_CONFIG_HOME")})
sys.path.insert(0, str(HERE))
import chat  # noqa: E402
import projects  # noqa: E402
from tree import Tree  # noqa: E402


def story(*args):
    p = subprocess.run([sys.executable, str(HERE / "story.py"), *args], capture_output=True, text=True, env=ENV,
                       timeout=30)
    return p.returncode, p.stdout, p.stderr


class ChatTest(unittest.TestCase):
    def setUp(self):
        self.name = "Cold Start " + self.id().rsplit("_", 1)[-1]
        code, out, err = story("new", "--json", self.name)
        self.assertEqual(code, 0, err)
        self.root = Path(json.loads(out)["path"])

    def test_guide_points_at_the_overview_and_characters(self):
        text = (self.root / ".claude/CLAUDE.md").read_text()
        self.assertIn(f"# {self.name}", text)
        self.assertIn("`Overview.md`", text)
        self.assertIn("`Characters/`", text)
        self.assertIn(f"story -p {shlex.quote(self.name)} tree", text)
        # Not one of the story's files
        self.assertNotIn(".claude", json.dumps(Tree(self.root).rows()))

    def test_a_name_with_dollar_or_backtick_reaches_the_command_as_it_is(self):
        # "Bob's $5 story" in double quotes was the shell's $5; a backtick would have run a command (#4795)
        for name in ("Bob's $5 story", "a `touch x` b", 'say "hi"', "plain"):
            out = subprocess.run(["bash", "-c", "printf %s " + chat.quoted(name)], capture_output=True, text=True,
                                 cwd=self.root, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
            self.assertEqual(out.stdout, name)
        self.assertFalse((self.root / "x").exists())

    def test_an_older_guide_gets_the_safe_quoting(self):
        # A CLAUDE.md made before #4795 had story -p "Cost $5": rewritten there, the user's own lines kept
        root = Path(TMP.name) / "older"
        (root / ".claude").mkdir(parents=True)
        md = root / ".claude/CLAUDE.md"
        md.write_text('Run `story -p "Cost $5" tree`.\nMy own line.\n')
        chat.guide("Cost $5", root)
        self.assertEqual(md.read_text(), "Run `story -p 'Cost $5' tree`.\nMy own line.\n")

    def test_guide_is_the_users_once_made(self):
        path = self.root / ".claude/CLAUDE.md"
        path.write_text("Mine\n")
        chat.guide(self.name, self.root)
        self.assertEqual(path.read_text(), "Mine\n")
        # A story with a CLAUDE.md of its own gets none
        other = self.root / "elsewhere"
        other.mkdir()
        (other / "CLAUDE.md").write_text("Its own\n")
        chat.guide("Other", other)
        self.assertFalse((other / ".claude").exists())

    def test_say_is_tasks_chat_with_the_story(self):
        (self.root / ".claude/CLAUDE.md").unlink()
        a = chat.argv(self.name, self.root, "say", ["--json", "--replace", "old", "--", "Who", "is", "Jack?"])
        self.assertEqual(a[1:3], [str(chat.TASKS_CLI), "chat"])
        self.assertEqual(a[a.index("--dir") + 1], str(self.root))
        self.assertEqual(a[a.index("--name") + 1], f"{self.name} · Story")
        self.assertIn("read\n   Overview.md and the character's file in Characters/", a[a.index("--system") + 1])
        self.assertEqual(a[a.index("say"):], ["say", chat.key(self.root), "--", "Who", "is", "Jack?"])
        self.assertLess(a.index("--replace"), a.index("say"))
        self.assertTrue((self.root / ".claude/CLAUDE.md").exists())      # made again before the first line
        # Show takes no folder or rules; an action of another name is refused
        b = chat.argv(self.name, self.root, "show", ["--json"])
        self.assertEqual(b[3:], ["--json", "show", chat.key(self.root), "--"])
        with self.assertRaises(projects.StoryError):
            chat.argv(self.name, self.root, "delete", [])

    def test_rules_name_the_storys_images(self):
        rules = chat.system(self.name, self.root)
        self.assertIn(f"story -p {shlex.quote(self.name)} images", rules)
        self.assertNotIn("The story's images now", rules)                   # none yet
        (self.root / "Characters/Jack.md").write_text("# Jack\n")
        (self.root / "Characters/Jack.jpg").write_bytes(b"x")
        (self.root / "sea.png").write_bytes(b"x")
        (self.root / "Overview.md").write_text("# Overview\n\n![](sea.png)\n")
        rules = chat.system(self.name, self.root)
        self.assertIn("- `Characters/Jack.jpg`: Jack's picture", rules)
        self.assertIn("- `sea.png`, shown in Overview.md", rules)
        self.assertIn("Read one with the Read tool", (self.root / ".claude/CLAUDE.md").read_text())

    def test_show_through_tasks(self):
        code, out, err = story("-p", self.name, "chat", "show", "--json")
        self.assertEqual(code, 0, err)
        shown = json.loads(out)
        self.assertEqual((shown["key"], shown["session"], shown["thread"]), (chat.key(self.root), "", []))
        code, out, err = story("-p", self.name, "chat", "stop")
        self.assertEqual(code, 1)
        self.assertIn("no session", err)

    def test_prefs(self):
        self.assertEqual(json.loads(story("prefs", "--json")[1])["claude"], "shown")
        self.assertEqual(json.loads(story("prefs", "--json", "--claude", "hidden")[1])["claude"], "hidden")
        self.assertEqual(json.loads(story("prefs", "--json")[1])["claude"], "hidden")
        story("prefs", "--claude", "shown")


if __name__ == "__main__":
    unittest.main()
