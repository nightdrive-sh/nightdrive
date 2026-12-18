#!/usr/bin/env python3
"""Claude beside the list in Mail itself, offscreen (writing_app.py, #5133), with no Claude: its proposals are made by its
tools, as it would call them, and the test presses the cards. Accept moves only what the card had and ⌘Z takes it back,
Dismiss does nothing, a reply opens in the writing window and is nowhere before that, a receiver from outside the thread is
asked about once more, only a thread is a link, and no key reaches a list out of sight.
`.github/ci/check.py --test plugins/mail/app/claude_window_test.py`"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import writing_app  # noqa: E402

MARIA = "Maija <maija@harbour.example>"
EVIL = "petri@evil.example"
# The kit's and the app's parts by what they hold, as the card has them
FIND = """
(() => { const all = [], go = o => { if (!o) return; all.push(o); for (const c of o.children || []) go(c); if (o.contentItem) go(o.contentItem) }
         go(claude); return all })()
"""


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class ClaudeBeside(unittest.TestCase):
    def setUp(self):
        self.m = m = writing_app.Mail()
        self.addCleanup(m.close)
        self.addCleanup(lambda: self.assertNotRegex(m.tail(), "TypeError|ReferenceError|Binding loop"))
        for part in ("config/mcp", "plugins/tasks"):
            shutil.copytree(writing_app.REPO / part, m.dir / "repo" / part, symlinks=True)
        own = m.home / ".local/bin/claude"      # where Claude Code installs itself (claude_chat.claude)
        own.parent.mkdir(parents=True)
        own.write_text("#!/bin/bash\nexit 0\n")
        own.chmod(0o755)
        for acc in ("one", "two"):
            for folder in ("Archive", "Spam", "Trash"):
                for sub in ("cur", "new", "tmp"):
                    (m.root / acc / folder / sub).mkdir(parents=True)
        self.mail("boat", 10)
        self.mail("sale", 11)
        self.mail("lamps", 12)
        conf = m.home / ".config/nightmail/settings.json"
        conf.write_text('{"account": "two", "claudeChat": true}')

    def mail(self, name, hour, answers=""):
        back = f"In-Reply-To: <{answers}@harbour.example>\nReferences: <{answers}@harbour.example>\n" if answers else ""
        self.m.insert("two/INBOX", f"From: {MARIA}\nTo: two@example.org\nSubject: {answers or name}\nMessage-ID: <{name}@harbour.example>\n"
                                   f"{back}Date: Mon, 07 Dec 2026 {hour}:00:00 +0200\n\nHello\n", "+inbox", "+unread")

    def start(self):
        self.m.start()
        self.m.until("win.threads.length === 3 && claude.can")
        self.m.js("win.showClaude(true)")
        self.said()

    def said(self):
        """A line of the user's, kept as nightmail chat say keeps what is on show"""
        code = "import sys, json; sys.path.insert(0, sys.argv[1]); import mail_chat; mail_chat.keep_showing(json.loads(sys.argv[2]))"
        show = {"account": "two", "folder": "INBOX", "open": "", "picked": "", "search": ""}
        subprocess.run(["python3", "-c", code, str(self.m.app.parent / "lib"), json.dumps(show)], env=self.m.env, check=True)

    def tool(self, name, **args):
        env = dict(self.m.env, NIGHTDRIVE_MCP="1", NIGHTDRIVE_MCP_OPTIONS="{}")
        out = subprocess.run([self.m.app.parent / "bin/nightmail", "chat", name], env=env, input=json.dumps(args), capture_output=True,
                             text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def ids(self):
        return {t["subject"]: t["id"] for t in self.tool("find", query="*")["threads"]}

    def cards(self, n):
        self.m.js("claude.readOffers()")
        self.m.until(f"claude.proposed.length === {n}")

    def press(self, label, what="clicked()"):
        self.m.js(f"{FIND.strip()}.filter(o => o.visible && o.label !== undefined && o.clicked && String(o.label).indexOf({label!r}) === 0)[0].{what}")

    def texts(self):
        return self.m.js(f"{FIND.strip()}.filter(o => o.visible && o.text !== undefined).map(o => String(o.text))")

    def files(self, folder):
        return sorted(m["Message-ID"].strip("<>").split("@")[0] for _, m in self.m.mail(folder))

    def propose_reply(self, **more):
        boat = self.ids()["boat"]
        self.tool("read", ids=[boat])
        self.tool("reply", message="boat@harbour.example", body="Yes, I take it.", **more)
        self.cards(1)

    def test_accept_moves_what_the_card_had_and_undo_takes_it_back(self):
        self.start()
        ids = self.ids()
        self.tool("propose", action="archive", ids=[ids["boat"], ids["sale"]])
        self.cards(1)
        self.assertIn("Archive 2 threads?", self.texts())
        self.assertEqual(self.files("INBOX"), ["boat", "lamps", "sale"])
        self.mail("later", 13, answers="boat")          # came after the card: it stays
        self.press("Archive 2")
        self.m.until("claude.proposed.length === 0 && !ops.steps.working")
        self.assertEqual((self.files("INBOX"), self.files("Archive")), (["lamps", "later"], ["boat", "sale"]))
        self.m.js("ops.undo()")
        self.m.wait(lambda: self.files("INBOX") == ["boat", "lamps", "later", "sale"], "⌘Z didn't bring them back")
        self.m.until("!ops.steps.working")
        self.assertEqual(self.m.notmuch("count", "tag:inbox").strip(), b"4")

    def test_the_keys_on_the_cards(self):
        self.start()
        ids = self.ids()
        self.tool("propose", action="archive", ids=[ids["boat"]])
        self.tool("propose", action="archive", ids=[ids["sale"]])
        self.cards(2)
        self.m.js("claude.offers.takeKeys()")
        self.m.until("claude.offers.keyIndex === 1")
        # More cards come: the keys' one stays in sight, as ⏎ presses it
        for action in ("archive", "read", "archive"):
            self.tool("propose", action=action, ids=list(ids.values()))
        self.cards(5)
        self.m.until("claude.offers.keyIndex === 1 && claude.offers.inSight()")
        self.m.js("claude.offers.press()")
        self.m.until("claude.proposed.length === 4 && !ops.steps.working")
        self.assertEqual(self.files("Archive"), ["sale"])
        self.assertFalse(self.m.js("claude.offers.activeFocus"))        # its card went: ⏎ now is the field's, not the next card's
        self.assertTrue(self.m.js("claude.activeFocus"))

    def test_a_thread_left_out_stays_and_dismiss_does_nothing(self):
        self.start()
        ids = self.ids()
        self.tool("propose", action="archive", ids=[ids["boat"], ids["sale"]])
        self.tool("propose", action="read", ids=[ids["sale"]])
        self.cards(2)
        self.press("Dismiss")
        self.m.until("claude.proposed.length === 1")
        self.assertEqual(self.files("INBOX"), ["boat", "lamps", "sale"])
        self.press("Mark 1")
        self.m.until("claude.proposed.length === 0 && !ops.steps.working")
        self.assertEqual(self.m.notmuch("count", "tag:unread", "and", "id:sale@harbour.example").strip(), b"0")
        self.tool("propose", action="archive", ids=[ids["boat"], ids["sale"]])
        self.cards(1)
        self.m.js(f"{FIND.strip()}.filter(o => o.off !== undefined && o.chosen)[0].off = {{ {json.dumps(ids['boat'].removeprefix('thread:'))}: true }}")
        self.press("Archive 1 thread")
        self.m.until("claude.proposed.length === 0 && !ops.steps.working")
        self.assertEqual(self.files("Archive"), ["sale"])

    def test_a_failure_leaves_the_card(self):
        self.start()
        self.tool("propose", action="archive", ids=[self.ids()["boat"]])
        self.cards(1)
        next(p for p in (self.m.root / "two/INBOX").rglob("*") if p.is_file() and "boat@" in p.read_text()).unlink()
        self.press("Archive 1")
        self.m.until("!ops.steps.working && toast.text !== ''")
        self.assertIn("Not done", self.m.js("toast.text"))
        self.cards(1)

    def test_a_reply_opens_and_is_nowhere_before(self):
        self.start()
        self.propose_reply()
        self.assertIn("Yes, I take it.", self.texts())
        self.assertEqual((self.files("Drafts"), self.m.js("composeWin.visible")), ([], False))
        self.press("Open")
        self.m.until("composeWin.visible && claude.proposed.length === 0")
        got = self.m.js("({ to: composeWin.composer.to.text, body: composeWin.composer.bodyEdit.text, id: composeWin.composer.replyId, out: composeWin.composer.outside })")
        self.assertEqual((got["to"], got["id"], got["out"]), ("Maija <maija@harbour.example>", "boat@harbour.example", []))
        self.assertTrue(got["body"].startswith("Yes, I take it."))
        self.m.js("composeWin.composer.trySend()")
        self.m.wait(lambda: self.m.smtp.got, "a reply to the thread's own people goes at the first press")

    def test_a_reply_taken_is_a_card_that_opens_its_draft(self):
        """#5471: Open on a reply's card leaves a card of it in the conversation, its subject and whom it answers; a
        click there opens the thread and its draft to write on"""
        # Tasks reads the conversation's transcript with Companion's reader (work.reader)
        shutil.copytree(writing_app.REPO / "config/companion", self.m.dir / "repo/config/companion", symlinks=True)
        sid = "5471aaaa-0000-4000-8000-000000000001"
        chats = self.m.home / ".config/nightdrive/tasks/chats.json"
        chats.parent.mkdir(parents=True, exist_ok=True)
        chats.write_text(json.dumps({"mail": {"session": sid}}))
        said = self.m.home / f".claude/projects/-mail-test/{sid}.jsonl"
        said.parent.mkdir(parents=True)
        said.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "Answer Maija"}}) + "\n")
        self.start()
        self.propose_reply()
        self.press("Open")
        self.m.until("composeWin.visible && claude.proposed.length === 0")
        self.m.js("composeWin.composer.save(composeWin.composer.fields(), false)")
        self.m.wait(lambda: self.files("Drafts"), "not saved")
        self.m.js("composeWin.visible = false")
        self.m.until("!composeWin.visible && composeWin.autosave.idle")
        card = f"{FIND.strip()}.filter(o => o.visible && o.shown !== undefined && o.item !== undefined && o.opened)[0]"
        self.m.js("claude.read()")
        self.m.until(f"!!{card}")
        self.assertEqual(self.m.js(f"[{card}.shown.name, {card}.shown.facts, {card}.shown.opens]"),
                         ["Re: boat", "Reply to Maija", True])
        self.m.js(f"{card}.opened({card}.item.ref)")
        self.m.until("composeWin.visible && composeWin.composer.replyId === 'boat@harbour.example'")
        self.assertTrue(self.m.js("composeWin.composer.bodyEdit.text").startswith("Yes, I take it."))

    def test_a_stranger_is_asked_about_once_more(self):
        self.start()
        self.propose_reply(add=[EVIL])
        self.assertTrue(any(EVIL in t and "added by Claude" in t for t in self.texts()))
        self.press("Open")
        self.m.until("composeWin.visible")
        self.assertEqual(self.m.js("composeWin.composer.strangers"), [EVIL])
        self.m.js("composeWin.composer.trySend()")
        self.assertIn("Not sent yet", self.m.js("composeWin.composer.status"))
        self.assertTrue(self.m.js("composeWin.visible"))
        self.assertEqual(self.m.smtp.began, 0)
        # Another receiver since the first press: asked again
        self.m.js("composeWin.composer.bcc.text = composeWin.composer.cc.text; composeWin.composer.cc.text = ''; composeWin.composer.outside = ['x@evil.example', composeWin.composer.outside[0]]; composeWin.composer.bcc.text += ', x@evil.example'")
        self.m.js("composeWin.composer.trySend()")
        self.assertTrue(self.m.js("composeWin.visible"))
        # Taken out, it goes at once
        self.m.js("composeWin.composer.bcc.text = ''")
        self.assertEqual(self.m.js("composeWin.composer.strangers"), [])
        self.m.js("composeWin.composer.trySend()")
        self.m.wait(lambda: self.m.smtp.got, "not sent")
        self.assertEqual(self.m.smtp.got[0][1], ["maija@harbour.example"])

    def test_a_draft_taken_up_again_still_tells_the_stranger(self):
        self.start()
        self.propose_reply(add=[EVIL])
        self.press("Open")
        self.m.until("composeWin.visible")
        self.m.js("composeWin.composer.bodyEdit.insert(0, 'Hi! '); composeWin.composer.save(composeWin.composer.fields(), false)")
        self.m.wait(lambda: self.files("Drafts"), "not saved")
        self.m.js("composeWin.visible = false")
        self.m.until("!composeWin.visible && composeWin.autosave.idle")
        self.m.js("win.pickFolder(2)")
        self.m.until("win.threads.length === 1 && win.messages.length > 0")
        self.m.js("win.compose('resume')")
        self.m.until("composeWin.visible && composeWin.composer.strangers.length === 1")
        # Not known yet, or not to be known: the first press doesn't send
        self.m.js("composeWin.composer.unsure.checking = true; composeWin.composer.trySend()")
        self.assertIn("looking up", self.m.js("composeWin.composer.status"))
        self.m.js("composeWin.composer.unsure.start(); composeWin.composer.unsure.unknown = true; composeWin.composer.trySend()")
        self.assertIn("Couldn't look up", self.m.js("composeWin.composer.status"))
        # Back from the outbox, also when the message it answers isn't there any more (no replyId), and after a reload
        self.m.js("mailKeep.resumeCompose({ heading: 'Reply', fields: composeWin.composer.fields(), replyId: '' })")
        self.m.until("composeWin.composer.strangers.length === 1")
        job = {"heading": "Reply", "f": self.m.js("composeWin.composer.fields()"), "replyId": "", "forwardId": "",
               "error": "x", "kept": True}
        self.m.js("composeWin.visible = false")
        self.m.until("!composeWin.visible && composeWin.autosave.idle")
        self.m.js(f"writer.take({json.dumps(job)}, false)")
        self.m.until("composeWin.visible && composeWin.composer.strangers.length === 1")
        self.assertEqual(self.m.smtp.began, 0)

    def test_only_a_thread_is_a_link(self):
        self.start()
        boat = self.ids()["boat"]
        self.cards(0)
        self.m.until("Object.keys(claude.known).length === 3")
        self.assertEqual(self.m.js(f"claude.refTip({boat!r})"), "Maija <maija@harbour.example>: boat")
        self.assertTrue(self.m.js("claude.refsOnly"))
        self.m.js(f"claude.openRef({boat!r})")
        self.m.until("win.messages.length === 1 && win.messages[0].id === 'boat@harbour.example'")
        self.m.js("claude.openRef('x or tag:inbox')")
        self.assertEqual(self.m.js("win.messages[0].id"), "boat@harbour.example")

    def test_no_key_reaches_a_list_out_of_sight(self):
        shell = self.m.app / "shell.qml"
        shell.write_text(shell.read_text().replace("implicitWidth: 1440", "implicitWidth: 600"))
        self.start()
        self.m.until("win.covered")
        key = "threadList.keyActs.pressed({ key: Qt.Key_D, modifiers: 0, text: 'd', matches: () => false, isAutoRepeat: false })"
        self.m.js(key)
        self.assertFalse(self.m.js("ops.steps.working"))
        self.assertEqual(self.files("INBOX"), ["boat", "lamps", "sale"])
        self.m.js("win.showClaude(false)")      # and in sight it trashes: the key above was a real one
        self.m.js(key)
        self.m.wait(lambda: len(self.files("Trash")) == 1, "d trashed nothing with the list on show")
        self.m.js("win.showClaude(true)")
        self.m.js("win.openMessage('boat@harbour.example', null)")
        self.assertFalse(self.m.js("win.claudeShown"))

    def test_the_first_time_and_access(self):
        conf = self.m.home / ".config/nightmail/settings.json"
        conf.write_text('{"account": "two"}')
        self.start()
        self.assertEqual(self.m.js("claude.chat"), [])
        self.assertTrue(any("goes to Anthropic" in t for t in self.texts()))
        self.press("Start")
        self.m.until("claude.chat.length === 1")
        self.m.wait(lambda: json.loads(conf.read_text()).get("claudeChat") is True, "the yes wasn't kept")


if __name__ == "__main__":
    unittest.main()
