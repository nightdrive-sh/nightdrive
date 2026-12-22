#!/usr/bin/env python3
"""Claude and your notes on mail (#5671), on the made-up mailbox (chat_mailbox.py): mail_thread gives them, mail_search
and Mail's own Claude find by them, mail_note writes, edits and deletes one only as its card showed, its undo takes that
back, and a note on mail Claude never gets is as if it weren't there.
`.github/ci/check.py --test plugins/mail/lib/claude_note_test.py`"""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(HERE), str(REPO / "config/mcp")]
import chat_mailbox  # noqa: E402
import notesearch  # noqa: E402
import registry  # noqa: E402
import run  # noqa: E402
import undo  # noqa: E402

BLOCK = {"blocked": ["bank.example"]}
BOAT, OFFER1, OFFER2, BANK = "boat@harbour.example", "offer1@timber.example", "offer2@example.org", "bank@bank.example"
TOOLS = {t.name: t for t in registry.read_file(HERE.parent / "mcp.json", HERE.parent, "mail")[0]}


class Box(chat_mailbox.Boxed):
    def nightmail(self, *args, data=None, claude=True, card=None):
        env = dict(self.box.env)
        if claude:
            env.update(NIGHTDRIVE_MCP="1", NIGHTDRIVE_MCP_OPTIONS=json.dumps(self.box.options))
        if card is not None:
            env["NIGHTDRIVE_MCP_CARD"] = json.dumps(card)
        return subprocess.run([chat_mailbox.NIGHTMAIL, *args], env=env, input=data or "", capture_output=True, text=True)

    def ok(self, *args, **kw):
        r = self.nightmail(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def fails(self, *args, **kw):
        r = self.nightmail(*args, **kw)
        self.assertEqual((r.returncode, r.stdout), (1, ""), r.stderr)
        return r.stderr.strip()

    def write(self, ident, text):
        """The user's own note"""
        return self.ok("note", "add", "--json", ident, text, claude=False)

    def notes(self):
        return [(n["message"], n["text"]) for n in self.ok("note", "list", "--json", claude=False)["notes"]]

    def argv(self, key, args):
        return run.expand(TOOLS["mail_note"].spec[key], args)[1:]

    def card(self, **args):
        return self.ok(*self.argv("card", args))

    def note(self, card=None, **args):
        """The tool as the server runs it, once the user allowed what its card showed"""
        return self.ok("claude-note", "run", data=json.dumps(args), card=card if card is not None else self.card(**args))

    def undo(self, answer):
        return self.nightmail(*self.argv("undo", answer))


class Reads(Box):
    def test_a_thread_gives_each_messages_notes(self):
        self.write(OFFER1, "Asked for a discount")
        n = self.write(OFFER1, "He said no")
        first, second = self.ok("thread", self.box.thread("offer1"))["messages"]
        self.assertEqual([x["text"] for x in first["notes"]], ["Asked for a discount", "He said no"])
        self.assertEqual(first["notes"][1], {k: n[k] for k in ("id", "text", "created", "updated")})
        self.assertNotIn("notes", second)

    def test_blocked_mails_notes_stay_out(self):
        self.write(BANK, "Moved the savings")
        self.box.options = BLOCK
        r = self.nightmail("thread", BANK)
        self.assertEqual((r.returncode, "savings" in r.stdout + r.stderr), (1, False))
        self.assertEqual(self.ok("search", "savings")["total"], 0)
        self.assertEqual(self.ok("search", "savings", claude=False)["total"], 1)
        self.assertNotIn("Your sign-in", self.found("savings"))

    def test_a_mixed_thread(self):
        self.write(OFFER1, "Asked for a discount")
        self.write(OFFER2, "Sent from the platform")
        self.box.options = {"blocked": ["tag:sent"]}
        got = self.nightmail("thread", self.box.thread("offer1")).stdout
        self.assertIn("discount", got)
        self.assertNotIn("platform", got)
        self.assertEqual(self.ok("search", "platform")["total"], 0)

    def test_mails_own_claude(self):
        self.write(BOAT, "Settled, door code: 482913")
        self.assertEqual(list(self.found("settled")), ["Boat for the weekend"])
        got = self.box.tool("read", ids=[self.box.thread("boat")])["threads"][0]["messages"][0]["notes"]
        self.assertEqual([n["text"] for n in got], ["Settled, door code: [code hidden]"])
        self.assertEqual(self.found("4829"), {})

    def test_search_with_the_mails_own_words(self):
        self.write(BOAT, "Paid 22.12.")
        for q, n in (("paid and from:maija", 1), ("paid from:olli", 0), ('"paid 22"', 1), ("pai", 0), ("pai*", 1)):
            with self.subTest(q):
                got = [t["id"] for t in self.ok("search", q)["threads"]]
                self.assertEqual(got.count(self.box.thread("boat")), n)

    def test_long_notes_cut_the_oldest_texts(self):
        for i in range(4):
            self.box.insert("two/Archive", chat_mailbox.mail("Olli <olli@timber.example>", chat_mailbox.ME, "Long", f"{i} " + "word " * 3800,
                                                             10 + i, mid=f"long{i}@timber.example", answers="long0@timber.example" if i else ""))
        self.before = self.box.state()
        for i in range(3):
            self.write(f"long{i}@timber.example", "note " * 1900)
        got = self.nightmail("thread", "long3@timber.example").stdout
        self.assertLess(len(got), run.OUTPUT_MAX)
        cut = [m.get("cut", 0) for m in json.loads(got)["messages"]]
        self.assertGreater(cut[0], 0)
        self.assertEqual(cut[-1], 0)

    def test_masked(self):
        self.assertIn("messages.notes.text", TOOLS["mail_thread"].spec["mask"])


class Writes(Box):
    def test_add_and_undo(self):
        card = self.card(action="add", id=BOAT, text="Paid 22.12.")
        self.assertEqual(list(card), ["On the message"])
        self.assertTrue(card["On the message"].startswith("Boat for the weekend\nMaija Meri"))
        self.assertEqual(self.notes(), [])
        got = self.note(card, action="add", id=BOAT, text="Paid 22.12.")
        self.assertEqual(self.notes(), [(BOAT, "Paid 22.12.")])
        self.assertEqual(got["line"], "Wrote a note in Mail: Paid 22.12.")
        self.assertEqual(self.undo(got).returncode, 0)
        self.assertEqual(self.notes(), [])

    def test_a_thread_is_its_newest_message(self):
        self.note(action="add", id=self.box.thread("offer1"), text="-5 % asked")
        self.assertEqual(self.notes(), [(OFFER2, "-5 % asked")])

    def test_a_text_that_begins_as_an_option(self):
        self.note(action="add", id=BOAT, text="--note=x")
        self.assertEqual(self.notes(), [(BOAT, "--note=x")])

    def test_edit_and_undo(self):
        n = self.write(BOAT, "Paid")
        card = self.card(action="edit", note=n["id"], text="Paid 22.12.")
        self.assertEqual(card["The note now"], "Paid")
        got = self.note(card, action="edit", note=n["id"], text="Paid 22.12.")
        self.assertEqual((got["note"], self.notes()), (n["id"], [(BOAT, "Paid 22.12.")]))
        self.assertEqual(self.undo(got).returncode, 0)
        self.assertEqual(self.notes(), [(BOAT, "Paid")])

    def test_delete_and_undo(self):
        n = self.write(BOAT, "Paid")
        got = self.note(action="delete", note=n["id"])
        self.assertEqual(got["line"], "Deleted a note in Mail")      # undo_change gives it unmasked
        self.assertEqual(self.notes(), [])
        self.assertEqual(self.undo(got).returncode, 0)
        self.assertEqual(self.ok("note", "list", "--json", claude=False)["notes"], [n])

    def test_changed_while_the_card_was_up(self):
        n = self.write(BOAT, "Paid")
        card = self.card(action="delete", note=n["id"])
        self.ok("note", "edit", "--json", n["id"], "Not paid", claude=False)
        for args in ({"action": "delete", "note": n["id"]}, {"action": "edit", "note": n["id"], "text": "x"}):
            self.assertIn("while the card was on screen", self.fails("claude-note", "run", data=json.dumps(args), card=card))
        self.assertEqual(self.notes(), [(BOAT, "Not paid")])

    def test_an_undo_leaves_what_the_user_wrote_since(self):
        got = self.note(action="add", id=BOAT, text="Paid")
        self.ok("note", "edit", "--json", got["note"], "Paid, by card", claude=False)
        self.assertEqual(self.undo(got).returncode, 1)
        self.assertEqual(self.notes(), [(BOAT, "Paid, by card")])

    def test_a_hidden_code_isnt_written_over(self):
        n = self.write(BOAT, "Door code: 482913")
        call = {"action": "edit", "note": n["id"], "text": "Door code: [code hidden], ring twice"}
        said = self.fails(*self.argv("card", call))
        self.assertIn("would be lost", said)
        self.assertNotIn("482913", said)
        self.fails("claude-note", "run", data=json.dumps(call))
        self.assertEqual(self.notes(), [(BOAT, "Door code: 482913")])

    def test_blocked_mail_isnt_there(self):
        n = self.write(BANK, "Moved the savings")
        self.box.options = BLOCK
        missing = self.fails(*self.argv("card", {"action": "add", "id": "none@bank.example", "text": "x"}))
        self.assertEqual(self.fails(*self.argv("card", {"action": "add", "id": BANK, "text": "x"})),
                         missing.replace("none@bank.example", BANK))
        other = "20261222-120000-00000000"
        missing = self.fails(*self.argv("card", {"action": "delete", "note": other}))
        for args in ({"action": "delete", "note": n["id"]}, {"action": "edit", "note": n["id"], "text": "x"}):
            self.assertEqual(self.fails(*self.argv("card", args)), missing.replace(other, n["id"]))
            self.assertEqual(self.fails("claude-note", "run", data=json.dumps(args)), missing.replace(other, n["id"]))
        self.assertIn("No message or thread", self.fails(*self.argv("card", {"action": "add", "id": self.box.thread("bank"), "text": "x"})))
        self.assertEqual(self.notes(), [(BANK, "Moved the savings")])

    def test_what_a_call_may_have(self):
        for args in ({"action": "add", "text": "x"}, {"action": "delete", "note": "20261222-120000-00000000", "text": "x"},
                     {"action": "edit", "id": BOAT, "text": "x"}, {"action": "add", "id": BOAT, "text": " \n "}, {"action": "burn"},
                     {"action": "add", "id": "tag:inbox", "text": "x"}, {"action": "delete", "note": "../../x"}):
            with self.subTest(args):
                self.fails("claude-note", "run", data=json.dumps(args))
        self.assertEqual(self.notes(), [])


class Asks(Box):
    """Through the server: the card before it, the undo after it, and what Claude gets back"""
    def call(self, answer, **args):
        import confirm
        cards, offered = [], []

        def ask(tool, arguments):
            cards.append(confirm.card(tool, arguments))
            return answer
        rules = SimpleNamespace(decide=lambda *a: "allow", value=lambda *a: "allow")
        reg = registry.Registry(log=self.fail)
        reg.rules, reg.confirm = rules, SimpleNamespace(ask=ask)
        reg.undo = SimpleNamespace(before=undo.before, offer=lambda *a: offered.append(a))
        path = f"{HERE.parent / 'bin'}:{self.box.env['PATH']}"
        with mock.patch.object(reg, "visible", return_value=TOOLS), mock.patch.dict("os.environ", {**self.box.env, "PATH": path}):
            try:
                return reg.call("mail_note", args), cards, offered
            except run.ToolError as e:
                return str(e), cards, offered

    def test_nothing_before_the_card_allows(self):
        said, cards, _ = self.call(False, action="add", id=BOAT, text="Paid 22.12.")
        self.assertIn("didn't allow", said)
        self.assertEqual([f["label"] for f in cards[0]["fields"]], ["On the message", "Does", "The note's text", "Message"])
        self.assertEqual(self.notes(), [])

    def test_allowed(self):
        got, cards, offered = self.call(True, action="add", id=BOAT, text="Paid 22.12.")
        self.assertEqual((len(cards), self.notes()), (1, [(BOAT, "Paid 22.12.")]))
        self.assertEqual(set(got["structuredContent"]), {"action", "note", "message"})
        tool, args, answer, state = offered[0]
        argv = run.undo_argv(tool, args, answer, state)
        self.assertTrue(undo.same_command(tool.spec["undo"], argv, strict=True))
        self.ok(*argv[1:])
        self.assertEqual(self.notes(), [])


class Query(unittest.TestCase):
    NOTES = [{"message": "a", "text": "Maksettu 22.12. kortilla"}, {"message": 'b"x', "text": "Kysy Äidiltä: ei ole maksettu"}]

    def test_words(self):
        a, b = 'id:"a"', 'id:"b""x"'
        for q, want in {
                "": "", "invoice": "invoice", "kortilla": f"(kortilla or {a})", "MAKSETTU": f"(MAKSETTU or {b} or {a})",
                "maks": "maks", "maks*": f"(maks* or {b} or {a})", "2*": "2*", "22.12.": f"(22.12. or {a})",
                "äidiltä": f"(äidiltä or {b})", "from:kysy kysy": f"from:kysy (kysy or {b})",
                "subject:(kysy or ei) kysy": f"subject:(kysy or ei) (kysy or {b})", "path:/kysy ei/ kysy": f"path:/kysy ei/ (kysy or {b})",
                "thread:{kysy ei} x": "thread:{kysy ei} x", '"ei ole"': f'("ei ole" or {b})', '"ole ei"': '"ole ei"', '"ei ole': '"ei ole',
                "not kysy": f"not (kysy or {b})", "(kysy or lasku) and tag:inbox": f"((kysy or {b}) or lasku) and tag:inbox",
                "-kysy": "-kysy", "kysy near ei": "kysy near ei", "*": "*", "subject:": "subject:"}.items():
            with self.subTest(q):
                self.assertEqual(notesearch.query(q, self.NOTES), want)
                self.assertEqual(notesearch.query(q, []), q)

    def test_many_notes(self):
        many = [{"message": f"m{i}", "text": "a"} for i in range(1000)]
        self.assertEqual(notesearch.query("a", many).count("id:"), notesearch.MOST)
        long = [{"message": f"{'m' * 80}{i}@example.com", "text": "a b c d e f g h"} for i in range(1000)]
        self.assertLess(len(notesearch.query('a b "c d" e f g h', long)), notesearch.ROOM + 200)


if __name__ == "__main__":
    unittest.main()
