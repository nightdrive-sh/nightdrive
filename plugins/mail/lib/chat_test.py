#!/usr/bin/env python3
"""Mail's own Claude (#5133), its tools on a made-up mailbox (chat_mailbox.py): what it finds and reads, the limits for one
message of the user's, and its proposals, which change nothing. `.github/ci/check.py --test plugins/mail/lib/chat_test.py`"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import chat_mailbox  # noqa: E402
import chat_offer  # noqa: E402
import chat_read  # noqa: E402
import mail_chat  # noqa: E402
import claude_chat  # noqa: E402  (on the path by mail_chat)
from chat_mailbox import ME, mail  # noqa: E402


class Finds(chat_mailbox.Boxed):
    def test_the_account_on_show_without_spam_and_trash(self):
        got = self.found()
        self.assertIn("Receipt 1042", got)
        self.assertFalse({"Work hours", "You have won", "Old matter"} & set(got))
        self.assertIn("Work hours", self.found(account="all"))
        self.assertEqual(set(self.found("subject:won or tag:spam or folder:two/Spam")), set())
        self.refused("No account", "find", query="*", account="three")

    def test_spam_only_while_it_is_on_show(self):
        self.box.said(folder="Spam")
        got = self.found()
        self.assertIn("You have won", got)
        self.assertNotIn("Old matter", got)
        self.assertIn("won", self.box.tool("read", ids=[got["You have won"]["id"]])["threads"][0]["subject"])
        self.box.said()     # the next line is written elsewhere: what was found before isn't read either
        self.assertIn("gone", self.box.tool("read", ids=[got["You have won"]["id"]])["threads"][0])

    def test_what_tells_who_waits(self):
        got = self.found()
        self.assertTrue(got["Offer for the terrace"]["last"]["mine"])
        self.assertFalse(got["Boat for the weekend"]["last"]["mine"])
        self.assertEqual([got[s]["newsletter"] for s in ("Winter sale", "Boat for the weekend")], [True, False])
        self.assertEqual(got["Offer for the terrace"]["messages"], 2)

    def test_what_is_on_show(self):
        boat, sale = self.box.thread("boat"), self.box.thread("news1")
        self.box.said(open=boat, picked=[boat, sale])
        got = self.box.tool("here")
        self.assertEqual((got["open"]["id"], [t["id"] for t in got["picked"]]), (boat, [boat, sale]))
        self.assertEqual([a["own_folders"] for a in got["accounts"]], [[], ["Offers"]])
        self.assertEqual(self.box.tool("read", ids=[boat])["threads"][0]["messages"][0]["id"], "boat@harbour.example")

    def test_blocked_mail_isnt_there(self):
        self.box.options = {"blocked": ["bank.example"]}
        self.assertNotIn("Your sign-in", self.found())
        self.box.said(open=self.box.thread("bank"))
        self.assertIsNone(self.box.tool("here")["open"])


class Limits(chat_mailbox.Boxed):
    def test_threads_for_one_message(self):
        for i in range(chat_read.THREADS + 3):
            self.box.insert("two/INBOX", mail("Many <many@example.net>", ME, f"Many {i}", "Hello", 1, mid=f"many{i}@example.net"))
        self.before = self.box.state()
        ids = [t["id"] for t in self.found("from:many", limit=100).values()]
        self.assertEqual(len(ids), chat_read.THREADS + 3)
        left = []
        for i in range(0, len(ids), 10):
            got = self.box.tool("read", ids=ids[i:i + 10])
            left += got.get("left_out", [])
        self.assertEqual(left, ids[-3:])
        shown = self.box.window("offers")["read"]
        self.assertEqual((len(shown["threads"]), shown["left"]), (chat_read.THREADS, 3))
        self.assertNotIn("left_out", self.box.tool("read", ids=ids[:2]))        # read already: no new ones
        self.box.said()                                                         # the next message lets it go on
        self.assertEqual(self.box.window("offers")["read"], {"threads": [], "left": 0})
        self.assertNotIn("left_out", self.box.tool("read", ids=ids[-3:]))

    def test_long_threads_are_cut_from_the_oldest(self):
        for i in range(5):
            self.box.insert("two/INBOX", mail("Long <long@example.net>", ME, "Long", f"{i}" * 15000, 1 + i, mid=f"long{i}@example.net",
                                              answers="long0@example.net" if i else ""))
        self.before = self.box.state()
        got = self.box.tool("read", ids=[self.found("subject:long")["Long"]["id"]])["threads"][0]["messages"]
        self.assertEqual([len(m["text"]) for m in got], [0, 0, 10000, 15000, 15000])
        self.assertEqual(got[2]["cut"], 5000)

    def test_only_what_was_found(self):
        self.refused("in this conversation", "read", ids=[self.box.thread("boat")])
        self.refused("in this conversation", "read", ids=["thread:0 or tag:inbox"])
        self.refused("in this conversation", "propose", action="archive", ids=[self.box.thread("boat")])

    def test_a_new_conversation_knows_nothing(self):
        boat = self.found()["Boat for the weekend"]["id"]
        self.box.tool("propose", action="archive", ids=[boat])
        kept = self.box.dir / ".config/nightdrive/tasks/chats.json"         # Tasks' list of conversations
        self.assertEqual(self.box.run("new").returncode, 1)                 # none to end: what it knows stays
        self.assertEqual(len(self.box.window("offers")["offers"]), 1)
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text('{"mail": {"session": "1b4e28ba-2fa1-11d2-883f-0016d3cca427"}}')
        done = self.box.run("new")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.box.window("offers"), {"offers": [], "threads": {}, "read": {"threads": [], "left": 0}})
        self.refused("hasn't written", "find", query="*")


class Proposes(chat_mailbox.Boxed):
    def test_threads_as_the_index_has_them(self):
        got = self.found()
        ids = [got[s]["id"] for s in ("Winter sale", "New lamps", "Receipt 1042")]
        said = self.box.tool("propose", action="archive", ids=ids)
        self.assertEqual((said["threads"], said["left_out"]), (2, [ids[2]]))
        offer = self.box.window("offers")["offers"][0]
        self.assertEqual([(t["subject"], t["messages"]) for t in offer["threads"]],
                         [("Winter sale", [{"id": "news1@shop.example", "place": "two/INBOX"}]),
                          ("New lamps", [{"id": "news2@shop.example", "place": "two/INBOX"}])])

    def test_only_the_inboxs_own_messages_move(self):
        self.box.tool("propose", action="archive", ids=[self.found()["Offer for the terrace"]["id"]])
        self.assertEqual([m["id"] for m in self.box.window("offers")["offers"][0]["threads"][0]["messages"]], ["offer1@timber.example"])

    def test_move_to_a_folder_there_is(self):
        offer = [self.found()["Offer for the terrace"]["id"]]
        self.box.tool("propose", action="move", ids=offer, folder="Offers")
        self.assertEqual(self.box.window("offers")["offers"][0]["to"], "Offers")
        for folder in ("Trash", "Spam", "Sent", "../one/INBOX", "", "New one"):
            self.refused("No folder", "propose", action="move", ids=offer, folder=folder)
        self.refused("action is", "propose", action="delete", ids=offer)

    def test_read_and_unread(self):
        got = self.found()
        both = [got["Winter sale"]["id"], got["New lamps"]["id"]]
        self.assertEqual(self.box.tool("propose", action="read", ids=both)["left_out"], both[1:])
        self.assertEqual(self.box.tool("propose", action="unread", ids=both)["left_out"], both[:1])

    def test_one_in_place_of_another(self):
        got = self.found()
        one = self.box.tool("propose", action="archive", ids=[got["Winter sale"]["id"]])["proposal"]
        two = self.box.tool("propose", action="archive", ids=[got["New lamps"]["id"]], replaces=one)["proposal"]
        self.assertEqual([o["id"] for o in self.box.window("offers")["offers"]], [two])
        self.assertTrue(self.box.window("settle", two, "accepted")["settled"])
        self.assertFalse(self.box.window("settle", two, "dismissed")["settled"])
        self.refused("No proposal", "propose", action="archive", ids=[got["New lamps"]["id"]], replaces=two)
        self.assertEqual([p["state"] for p in self.box.tool("here")["proposals"]], ["replaced", "accepted"])

    def test_a_reply(self):
        boat = self.found()["Boat for the weekend"]["id"]
        self.refused("read with mail_read", "reply", message="boat@harbour.example", body="Yes")
        self.box.tool("read", ids=[boat])
        said = self.box.tool("reply", message="boat@harbour.example", body="Hi Maija,\n\nyes, I'll take it.")
        self.assertEqual((said["to"], said["cc"], said["user_is_warned_of"]), (["maija@harbour.example"], [], []))
        offer = self.box.window("offers")["offers"][0]
        f = offer["fields"]
        self.assertEqual((f["account"], f["subject"], f["in_reply_to"]), ("two", "Re: Boat for the weekend", "<boat@harbour.example>"))
        self.assertTrue(f["body"].startswith("Hi Maija,\n\nyes, I'll take it.\n\n"))
        self.assertIn("Testi\n\nOn Thu 10 Dec 2026, 10:00, Maija Meri wrote:\n> Hi!", f["body"])


    def test_a_reply_taken_is_a_card(self):
        """#5471: a reply accepted into the writing window is a card in the conversation, by its thread and the message it
        answers; threads archived add none"""
        self.box.talked([("user", "Answer Maija"), ("assistant", "Proposed a reply.")])
        got = self.found()
        boat = got["Boat for the weekend"]["id"]
        self.box.tool("read", ids=[boat])
        self.box.tool("reply", message="boat@harbour.example", body="Yes, I'll take it.")
        reply = self.box.window("offers")["offers"][0]["id"]
        self.assertTrue(self.box.window("settle", reply, "accepted")["settled"])
        archive = self.box.tool("propose", action="archive", ids=[got["Winter sale"]["id"]])["proposal"]
        self.box.window("settle", archive, "accepted")
        thread = self.box.window("show", "--json")["thread"]
        cards = [line["from"]["items"] for line in thread if line.get("kind") == "added"]
        ref = json.dumps(["reply", boat.removeprefix("thread:"), "boat@harbour.example"])
        self.assertEqual(cards, [[{"ref": ref, "title": "Re: Boat for the weekend"}]])


class Conversation(unittest.TestCase):
    def test_its_tools_and_nothing_else(self):
        with mock.patch.object(claude_chat, "why_not", return_value=""), \
             mock.patch.object(mail_chat.CHAT, "keep_showing") as kept, mock.patch.object(mail_chat.CHAT, "folder", return_value="/x"), \
             mock.patch.object(mail_chat.CHAT, "rights", return_value={"read": "ask", "modify": "allow"}):
            a = mail_chat.CHAT.argv("say", ["--json", "--account=two", "--folder=INBOX", "--open=abc", "--", "--folder=Spam"])
        self.assertEqual(a[a.index("--only-tools") + 1], "mail_here,mail_find,mail_read,mail_propose,mail_reply")
        self.assertEqual(kept.call_args[0][0]["folder"], "INBOX")       # what the user wrote is no option
        self.assertEqual(a[-4:], ["say", "mail", "--", "--folder=Spam"])
        self.assertNotIn("--account=two", a)

    def test_no_reading_no_talk(self):
        with mock.patch.object(claude_chat, "why_not", return_value=""), \
             mock.patch.object(mail_chat.CHAT, "rights", return_value={"read": "no", "modify": "no"}), \
             self.assertRaisesRegex(mail_chat.ChatError, "Access › Mail"):
            mail_chat.CHAT.argv("say", ["--", "hi"])

    def test_its_tools_are_its_own(self):
        """No other session has them, one yes covers one message, and Modify: No takes the proposals away"""
        tools = {t["name"]: t for t in json.loads((HERE.parent / "mcp.json").read_text())["tools"]}
        for name in mail_chat.TOOLS:
            t = tools[name]
            self.assertEqual((t["env"], t["class"], t["asks_once"]), ("NIGHTDRIVE_MCP_ONLY", "read", ["nightmail", "chat", "turn"]), name)
            self.assertEqual(t.get("needs"), "modify" if name in ("mail_propose", "mail_reply") else None)
        self.assertEqual(tools["mail_propose"]["inputSchema"]["properties"]["ids"]["maxItems"], chat_offer.MOST)
        self.assertEqual(tools["mail_find"]["inputSchema"]["properties"]["limit"]["maximum"], chat_read.HITS)
        self.assertEqual(tools["mail_reply"]["inputSchema"]["properties"]["body"]["maxLength"], chat_offer.BODY)


if __name__ == "__main__":
    unittest.main()
