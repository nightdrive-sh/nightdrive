#!/usr/bin/env python3
"""The pictures of an app's own conversation (chat_files.py, #5810): kept in Tasks' folder for the app from ⌘V until the
conversation ends, for every app with the kit's ClaudeChat. Run with
`.github/ci/check.py --test plugins/tasks/lib/chat_files_test.py`. Claude Code is work_test.py's fake."""

import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import chat  # noqa: E402
import chat_files  # noqa: E402
import chat_test  # noqa: E402

PLUGINS = HERE.parents[1]
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")
# Each app's command, the words before its chat's paste, and whether its Claude has no Read (pictures alone)
APPS = {"home": ("home/bin/nighthome", True), "files": ("files/bin/files", True), "mail": ("mail/bin/nightmail", True),
        "calendar": ("calendar/bin/calendar", True), "deck": ("deck/bin/deck-window", True),
        "notes": ("notes/bin/notes", True), "story": ("story/bin/story", False)}


class Files(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, fakes, ended, events = (getattr(chat_test.Chat, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "fakes", "ended", "events"))

    def picture(self, name="shot.png"):
        f = self.home / name
        f.write_bytes(PNG)
        return f

    def paste(self, app="home", name="shot.png"):
        """As the app's `chat paste` has Tasks keep it"""
        got = self.tasks("paste", "--json", "--list", "chat-" + app, "--pictures", "--", str(self.picture(name)))["pasted"]
        return Path(got[0]["path"])

    def say(self, key, text):
        return self.tasks("chat", "--json", "--dir", str(self.home), "--only-tools", "home_layout", "say", key, text)["session"]

    def test_every_app_takes_a_picture(self):
        """`chat paste` beside `chat can`, which ClaudeChat's pasteArgs count on: kept in the app's folder, taken back by
        ×, another file refused where Claude couldn't open it, and never a conversation's own to run"""
        doc = self.home / "notes.pdf"
        doc.write_bytes(b"%PDF")
        shot = self.picture()
        for app, (command, pictures) in APPS.items():
            def run(*args, **more):
                return subprocess.run([str(PLUGINS / command), "chat", *args], capture_output=True, text=True, timeout=60,
                                      env={**self.env, **more})
            with self.subTest(app=app):
                p = run("paste", "--json", "--list", "chat", "--", str(shot))
                self.assertEqual(p.returncode, 0, p.stderr)
                kept = Path(json.loads(p.stdout)["pasted"][0]["path"])
                self.assertEqual((kept.parent.name, kept.parent.parent.name, kept.read_bytes()), ("chat-" + app, "pasted", PNG))
                self.assertEqual(run("unpaste", "--json", "--", str(kept)).returncode, 0)
                self.assertFalse(kept.exists())
                p = run("paste", "--json", "--list", "chat", "--", str(doc))
                self.assertEqual(p.returncode == 0, not pictures, p.stderr)
                if pictures:
                    self.assertIn("pictures only, not notes.pdf", p.stderr)
                p = run("paste", "--json", "--", str(shot), NIGHTDRIVE_CHAT=app)
                self.assertIn("the user's to paste", p.stderr)

    def test_kept_until_the_conversation_ends(self):
        self.fakes()
        sent, unsent, other = self.paste(), self.paste(), self.paste("mail")
        # A path that isn't a conversation's, in the user's words: noted never, deleted never
        mine = self.picture("mine.png")
        pm = Path(self.tasks("paste", "--json", "--list", "nightdrive", "--", str(mine))["pasted"][0]["path"])
        sneaky = f"{sent.parent}/../nightdrive/{pm.name}"
        sid = self.say("home:pages", "\n\n".join(["Look", *(f"[Image: {p}]" for p in (sent, mine, pm, sneaky))]))
        self.ended(sid, 1)
        self.ended(self.say("mail", f"[Image: {other}]"), 1)
        self.assertTrue(sent.exists())
        self.tasks("chat", "--json", "new", "home:pages")
        self.assertFalse(sent.exists())
        for f in (unsent, other, mine, pm):         # one still in the field stays, and every other's
            self.assertTrue(f.exists(), f)
        kept = json.loads(next(self.home.rglob("chats.json")).read_text())
        self.assertEqual((chat_files.of(kept["home:pages"]), chat_files.of(kept["mail"])), ([], [str(other)]))

    def test_one_sent_in_two_stays_for_the_other(self):
        self.fakes()
        f = self.paste("forge")
        for key in ("forge:a", "forge:b"):
            self.ended(self.say(key, f"[Image: {f}]"), 1)
        self.tasks("chat", "--json", "new", "forge:a")
        self.assertTrue(f.exists())
        self.tasks("chat", "--json", "new", "forge:b")
        self.assertFalse(f.exists())

    def test_one_that_did_not_go_is_still_the_fields(self):
        """A message that failed to start isn't the conversation's: New conversation leaves its picture for Retry"""
        self.fakes()
        self.ended(self.say("home:pages", "Hi"), 1)
        f = self.paste()
        self.assertIn("goes with --sandbox", self.tasks("chat", "--dir", str(self.home), "--allow", "Bash(ls)", "say", "home:pages",
                                                        f"[Image: {f}]", ok=False).stderr)
        self.tasks("chat", "--json", "new", "home:pages")
        self.assertTrue(f.exists())

    def test_a_name_with_brackets(self):
        """"[Image: …]" ends at the first ]: the kept name has none, so Claude gets the picture and it goes in the end"""
        f = self.paste(name="shot [1].png")
        self.assertEqual(f.name, "shot (1).png")
        self.assertEqual(chat_files.message_pictures.MARK.findall(f"[Image: {f}]"), [str(f)])

    def test_an_answers_picture_follows_it(self):
        """An answer to Claude's question is words alone: without Read, its picture goes as a message, and only when the
        ask answered is the one that waits"""
        mark = f"[Image: {chat_files.paste.PASTED.resolve()}/chat-home/a.png]"
        words = f"This one\n\n{mark}"
        only = {"only": ["home_layout"]}
        # And never one that Claude's own choice names, nor a picture from elsewhere
        for spec, request, words, choice, sent in ((only, "q1", words, "No", 1), (only, "q0", words, "No", 0), ({}, "q1", words, "No", 0),
                                                   (only, "q1", words, words, 0), (only, "q1", "[Image: /etc/a.png]", "No", 0)):
            ask = {"id": "q1", "tool": "AskUserQuestion", "input": {"questions": [{"question": "Which?", "options": [{"label": choice}]}]}}
            f = self.home / "spec.json"
            f.write_text(json.dumps(spec))
            with mock.patch.object(chat, "own", return_value="sid"), \
                    mock.patch.object(chat.runs, "asking", return_value=ask), \
                    mock.patch.object(chat.runs, "files", return_value={"spec": f}), \
                    mock.patch.object(chat.runs, "answer", return_value={"tool": "AskUserQuestion"}) as answer, \
                    mock.patch.object(chat, "note_files") as noted, mock.patch.object(chat.runs, "say") as say:
                chat.permit("home:pages", True, [words], request=request)
            self.assertEqual([c.args for c in say.call_args_list], [("sid", mark)] * sent)
            self.assertEqual(bool(noted.call_args.args[1]), choice == "No" and words.endswith(mark))
            answer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
