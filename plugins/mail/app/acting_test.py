#!/usr/bin/env python3
"""What a key does, it does to the thread the list stands on (#4714): the app itself, offscreen (writing_app.py), through
the steps that once moved, answered or marked read another one. Run it with `.github/ci/check.py --test`.
NIGHTMAIL_TEST_REPO=CHECKOUT runs the same steps on another checkout's Mail."""

import json
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail  # noqa: E402

TRASH = 5
ICS = ("BEGIN:VCALENDAR\nMETHOD:REQUEST\nBEGIN:VEVENT\nUID:1\nEND:VEVENT\nEND:VCALENDAR\n")


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Base(unittest.TestCase):
    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)
        self.addCleanup(lambda: self.assertNotRegex(self.m.tail(), "TypeError|ReferenceError|Binding loop"))

    def mail(self, name, folder="two/INBOX", tags=("+inbox", "-unread"), minute=0, head="", body="Hello"):
        self.m.insert(folder, f"From: {name} <{name}@example.com>\nTo: two@example.org\nSubject: {name}\n{head}"
                              f"Message-ID: <{name}@example.com>\nDate: Mon, 07 Dec 2026 10:{minute:02}:00 +0200\n\n{body}\n", *tags)

    def inbox(self, names="abcde", **kw):
        """Threads a b c …, a the newest, with Mail open on a."""
        for i, n in enumerate(names):
            self.mail(n, minute=30 - i, **kw)
        self.m.start()
        self.m.until(f"win.threads.length === {len(names)} && win.messages.length === 1")
        self.still()

    def still(self):
        self.m.until("!reading.want && !ops.steps.working")

    def rows(self):
        return "".join(self.m.js("win.threads.map(t => t.subject)"))

    def current(self):
        return self.m.js("win.threads[win.current].subject")

    def go(self, name):
        self.m.js(f"win.open(win.threads.findIndex(t => t.subject === '{name}')); 0")
        self.m.until(f"win.messages.length && win.messages[0].subject === '{name}'")

    def subjects(self, folder):
        if not (self.m.root / "two" / folder).exists():
            return ""
        return "".join(sorted(m["Subject"] for p in (self.m.root / "two" / folder).glob("[cn]*/*")
                              for m in [self.m.parse(p)]))

    def said(self):
        return self.m.js("toast.text")

    def tagged(self, query):
        return int(self.m.notmuch("count", query))


class Moving(Base):
    def test_sent_copy_leaves_the_inbox_alone(self):
        """Your own answer deleted in Sent, and one that is in another account's inbox too: those stay, and ⌘Z brings back."""
        self.mail("a")
        self.mail("b", "two/Sent", ("-inbox", "-unread"), 1, "In-Reply-To: <a@example.com>\n")
        self.mail("c", "two/Sent", ("-unread",), 2)
        self.mail("c", "one/INBOX", ("+inbox", "-unread"), 2)
        self.m.start()
        self.m.until("win.messages.length === 2")
        self.m.js("win.pickFolder(1); 0")
        self.still()
        self.m.js("win.pickAll(); ops.trash(); 0")
        self.still()
        self.assertEqual((self.subjects("Trash"), self.subjects("INBOX")), ("bc", "a"))
        self.assertEqual(self.tagged("folder:two/INBOX and tag:inbox"), 1)
        self.assertEqual(self.tagged("folder:one/INBOX and tag:inbox"), 1)
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertEqual((self.subjects("Trash"), self.subjects("Sent")), ("", "bc"))
        self.assertEqual(self.tagged("tag:inbox and folder:/INBOX$/"), 2)

    def test_sorting_undone(self):
        """Sorted into a folder of your own and taken back; the step may be longer than one argument holds (#5829)."""
        for sub in ("cur", "new", "tmp"):
            (self.m.root / "two/Offers" / sub).mkdir(parents=True)
        self.inbox("ab")
        self.m.until("win.folders.some(f => f.dir === 'Offers')")
        self.m.js("ops.sortInto(win.folders.findIndex(f => f.dir === 'Offers'), [win.threads[0]], false); 0")
        self.still()
        self.assertEqual((self.subjects("Offers"), self.subjects("INBOX")), ("a", "b"))
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertEqual((self.subjects("Offers"), self.subjects("INBOX")), ("", "ab"))
        rule = "{account: win.account.id, folder: 'Offers', sender: 'b@example.com'}"
        self.m.js(f"win.sorter.undo({{added: [], removed: [{rule}], pad: 'x'.repeat(600000)}},"
                  " r => win.say(JSON.stringify(r))); 0")
        self.m.until("toast.text.indexOf('undone') >= 0 || toast.text.indexOf('error') >= 0")
        self.assertEqual(json.loads(self.said()), {"undone": True})

    def test_thousands_and_back(self):
        """More ids than one argument holds (512 KiB on 16k pages) lose the inbox tag, and ⌘Z brings each back (#5834)."""
        n, per = 3000, 10
        for i in range(n):
            mid, first = (f"{'m' * 172}{k:04}@b.c" for k in (i, i - i % per))
            (self.m.root / f"two/INBOX/cur/{i}:2,S").write_text(
                f"From: L <l@b.c>\nTo: two@example.org\nSubject: Many\nMessage-ID: <{mid}>\n"
                + (f"In-Reply-To: <{first}>\n" if mid != first else "")
                + f"Date: Mon, 07 Dec 2026 10:00:{i % per:02} +0200\n\nHello\n")
        # A stranger's id that reads as a query, were it not quoted, and one that stays where it is
        self.mail("odd")
        self.m.insert("two/INBOX", 'From: <o@b.c>\nSubject: Quoted\nMessage-ID: <x"or(tag:inbox)or"%41@b.c>\n'
                                   "Date: Mon, 07 Dec 2026 11:00:00 +0200\n\nHello\n", "+inbox", "-unread")
        self.m.notmuch("new", "--quiet")
        self.m.start()
        self.m.until(f"win.threads.length === {n // per + 2}")
        self.still()
        self.m.js("ops.moveThread('Trash', 'Moved to Trash', win.threads.filter(t => t.subject !== 'odd')); 0")
        self.m.wait(lambda: self.m.js("!ops.steps.working && !reading.want"), "never moved", 90)
        self.assertIn("⌘Z undoes", self.said())
        self.assertEqual(self.tagged("folder:two/Trash and not tag:inbox"), n + 1)
        self.assertEqual((self.tagged("tag:inbox"), self.subjects("INBOX")), (1, "odd"))
        self.m.js("ops.undo(); 0")
        self.m.wait(lambda: self.m.js("!ops.steps.working && !reading.want"), "never moved back", 90)
        self.assertIn("Undone", self.said())
        self.assertEqual(self.tagged("folder:two/INBOX and tag:inbox"), n + 2)

    def test_one_marked_stays_marked(self):
        self.inbox()
        self.go("c")
        self.m.js("win.markNext(); 0")
        self.mail("x", minute=40)
        self.m.js("win.reload(true); 0")
        self.still()
        self.assertEqual((self.rows(), self.current(), self.m.js("win.picked.length")), ("xabcde", "d", 1))
        self.m.js("ops.trash(); 0")
        self.still()
        self.assertEqual(self.subjects("Trash"), "c")
        self.assertEqual(self.current(), "d")

    def test_quick_d(self):
        self.inbox()
        self.go("b")
        self.m.js("ops.trash(); ops.trash(); 0")
        self.assertEqual((self.rows(), self.current()), ("ade", "d"))
        self.m.js("win.reload(true); 0")        # a read begun before they have moved doesn't bring them back
        self.still()
        self.assertEqual((self.rows(), self.current()), ("ade", "d"))
        self.assertEqual(self.subjects("Trash"), "bc")

    def test_undo_at_once(self):
        """⌘Z before the d has been carried out takes back that one, not the one before it."""
        self.inbox()
        self.m.js("ops.trash(); 0")
        self.still()
        self.m.js("ops.trash(); ops.undo(); 0")
        self.still()
        self.assertEqual((self.subjects("Trash"), self.rows()), ("a", "bcde"))
        self.assertIn("Undone", self.said())

    def test_closed_at_once(self):
        self.inbox()
        self.m.js("ops.trash(); ops.trash(); ops.trash(); win.visible = false; win.closed(); 0")
        self.m.ended()
        self.assertEqual(self.subjects("Trash"), "abc")

    def test_undo_that_fails(self):
        self.inbox()
        self.m.js("ops.trash(); 0")
        self.still()
        self.m.js("ops.archive(); 0")
        self.still()
        for p in (self.m.root / "two/Archive/cur").iterdir():
            p.unlink()
        self.m.js("ops.undo(); 0")
        self.assertNotIn("Undone", self.said())
        self.still()
        self.assertIn("Not undone", self.said())
        self.assertEqual(self.m.js("ops.steps.stack.length"), 2)
        self.m.js("ops.undo(); ops.undo(); 0")      # it can't be, and lets the step before it be
        self.still()
        self.assertIn("Undone", self.said())
        self.assertEqual(self.subjects("INBOX"), "acde")

    def test_one_folder_of_two_fails(self):
        self.inbox("ab", body="word")
        self.mail("c", "two/Sent", ("-inbox", "-unread"), body="word")
        self.m.js("win.search.text = 'word'; win.reload(false); 0")
        self.still()
        self.assertEqual(self.rows(), "abc")
        for p in (self.m.root / "two/Sent/cur").iterdir():
            p.unlink()
        for p in (self.m.root / "two/Sent/new").iterdir():
            p.unlink()
        self.m.js("win.pickAll(); ops.trash(); 0")
        self.still()
        self.assertEqual(self.subjects("Trash"), "ab")
        self.assertIn("Moved to Trash: 2 threads, but not all", self.said())
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertEqual(self.subjects("INBOX"), "ab")

    def test_move_fails(self):
        """Nothing moved: the thread is back in the list, and the toast says why."""
        self.inbox("ab")
        trash = self.m.root / "two/Trash"
        trash.write_text("in the way")
        self.m.js("ops.trash(); 0")
        self.still()
        self.assertEqual((self.rows(), self.current()), ("ab", "b"))
        self.assertIn("Trash", self.said())
        self.assertEqual(self.m.js("ops.steps.stack.length"), 0)

    def stuck(self, name):
        """The message in a new/ that is read-only, so its file can't be moved."""
        new = self.m.root / "two/INBOX/new"
        next(p for p in new.parent.glob("[cn]*/*") if self.m.parse(p)["Subject"] == name).rename(new / "stuck")
        self.m.notmuch("new", "--quiet")
        new.chmod(0o500)
        self.addCleanup(new.chmod, 0o700)

    def test_some_of_a_sort_fail(self):
        """Dragged into a folder of your own, one stuck: the senders are sorted from now on all the same."""
        for sub in ("cur", "new", "tmp"):
            (self.m.root / "two/Offers" / sub).mkdir(parents=True)
        self.inbox("abc")
        self.m.until("win.folders.some(f => f.dir === 'Offers')")
        self.stuck("b")
        self.m.js("ops.sortInto(win.folders.findIndex(f => f.dir === 'Offers'), win.threads.slice(), false); 0")
        self.still()
        self.assertEqual((self.subjects("Offers"), self.subjects("INBOX")), ("ac", "b"))
        self.assertIn("from now on, but not all", self.said())
        self.m.until("win.sorter.rules.length === 3")
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertEqual((self.subjects("INBOX"), self.tagged("tag:inbox")), ("abc", 3))
        self.m.until("win.sorter.rules.length === 0")

    def test_some_of_a_move_fail(self):
        """One message can't be moved: the others are out of the inbox with their ⌘Z, and the toast says why (#5840)."""
        self.inbox("abc")
        self.stuck("b")
        self.m.js("win.pickAll(); ops.trash(); 0")
        self.still()
        self.assertEqual((self.subjects("Trash"), self.rows()), ("ac", "b"))
        self.assertIn("but not all", self.said())
        self.assertEqual(self.tagged("tag:inbox"), 1)
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertIn("Undone", self.said())
        self.assertEqual((self.rows(), self.tagged("tag:inbox")), ("abc", 3))

    def test_undo_whose_tagging_failed(self):
        """The files came back without their tags: the next ⌘Z has none to move, and tags them (#5840)."""
        self.inbox("abc")
        self.m.js("win.pickAll(); ops.trash(); 0")
        self.still()
        real = (self.m.bin / "notmuch").read_text()
        self.m.stub("notmuch", real.replace("exec ", "[[ $1 == tag ]] && exit 1\nexec ", 1))
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertIn("Not undone", self.said())
        self.assertEqual((self.subjects("INBOX"), self.tagged("tag:inbox")), ("abc", 0))
        self.m.stub("notmuch", real)
        self.m.js("ops.undo(); 0")
        self.still()
        self.assertIn("Undone", self.said())
        self.assertEqual((self.rows(), self.tagged("tag:inbox")), ("abc", 3))

    def test_archive_in_a_search_of_all(self):
        self.inbox("abc", body="word")
        self.m.js("win.search.text = 'word'; win.reload(false); 0")
        self.still()
        self.go("b")
        self.m.js("ops.archive(); ops.archive(); 0")
        self.still()
        self.assertEqual((self.rows(), self.current(), self.subjects("Archive")), ("abc", "b", "b"))
        self.assertEqual(self.m.js("win.folders[win.homeOf(win.threads[1])].dir"), "Archive")


class Erasing(Base):
    def test_only_what_was_asked_about(self):
        for n in "ab":
            self.mail(n, "two/INBOX")
        self.m.start()
        self.m.until("win.threads.length === 2")
        self.m.js("win.pickAll(); ops.trash(); 0")
        self.still()
        self.m.js(f"win.pickFolder({TRASH}); 0")
        self.still()
        self.m.js("ops.emptyFolder(); 0")
        self.m.until("win.confirm !== null")
        self.assertIn("All 2 threads", self.m.js("win.confirm.detail"))
        self.mail("c", "two/Trash", ("-inbox", "-unread"))
        self.m.js("const r = win.confirm.run; win.confirm = null; r(); 0")
        self.still()
        self.assertEqual("".join(self.m.js("win.threads.map(t => t.subject)")), "c")
        self.assertIn("Deleted for good: 2 threads", self.said())
        self.m.js("ops.trash(); 0")
        self.m.until("win.confirm !== null")
        self.m.js("const r = win.confirm.run; win.confirm = null; r(); 0")
        self.still()
        self.assertEqual(self.m.js("win.threads.length"), 0)
        self.assertIn("Deleted for good: 1 thread", self.said())


class Answering(Base):
    def replied(self, code):
        self.m.js(code)
        self.m.until("composeWin.visible")
        return self.m.js("composeWin.composer.to.text + composeWin.composer.subject.text")

    def narrow(self):
        shell = self.m.app / "shell.qml"
        shell.write_text(shell.read_text().replace("implicitWidth: 1440", "implicitWidth: 500"))

    def test_narrow_window(self):
        self.narrow()
        for i, n in enumerate("abc"):
            self.mail(n, minute=30 - i)
        self.m.start()
        self.m.until("win.listOnly && win.threads.length === 3")
        self.still()
        self.m.js("win.openReader(); 0")
        self.m.until("win.messages[0].subject === 'a'")
        self.m.js("win.readerOpen = false; win.open(1); 0")
        self.assertIn("b@example.com", self.replied('win.compose("all"); 0'))

    def test_before_the_thread_has_come(self):
        self.inbox("abc")
        self.m.slow("show", 0.5)
        self.assertIn("b@example.com", self.replied('win.open(1); win.compose("all"); 0'))

    def test_draft_in_a_narrow_window(self):
        for i, n in enumerate("ab"):
            self.mail(n, "two/Drafts", ("-inbox", "-unread", "+draft"), 30 - i)
        self.narrow()
        self.m.start()
        self.m.js("win.pickFolder(2); 0")
        self.m.until("win.listOnly && win.threads.length === 2")
        self.still()
        self.m.js("win.openReader(); 0")
        self.m.until("win.messages.length === 1")
        self.m.js("win.readerOpen = false; win.open(1); 0")
        self.assertTrue(self.replied("writer.enter(() => {}); 0").endswith("b"))

    def test_notification_during_a_read(self):
        """A notification's Reply, and the timer's read of the list right after it: the reply still opens, to it."""
        self.inbox("abc")
        self.m.slow("search", 0.4)
        self.m.ipc("mail", "replyTo", "c@example.com")
        self.m.until("reading.turning")
        self.assertIn("c@example.com", self.replied("win.reload(true); 0"))
        self.assertEqual(self.current(), "c")


class Late(Base):
    def test_moved_on_meanwhile(self):
        self.inbox()
        self.m.slow("search", 0.6)
        self.m.js("win.reload(true); win.open(2); 0")
        self.still()
        self.assertEqual(self.current(), "c")
        self.m.until("win.messages[0].subject === 'c'")

    def test_an_earlier_list_comes_last(self):
        self.inbox()
        self.m.slow("search", 1.5)
        self.m.js("win.reload(true); 0")
        time.sleep(0.3)         # its notmuch is asleep by now, and the next isn't slow
        self.m.quick()
        self.m.js(f"win.pickFolder({TRASH}); 0")
        self.still()
        time.sleep(2)
        self.assertEqual(self.rows(), "")

    def test_another_folder_on_its_way(self):
        self.inbox()
        self.m.slow("search", 0.6)
        self.m.js(f"win.pickFolder({TRASH}); ops.trash(); ops.archive(); 0")
        self.assertIn("Still reading", self.said())
        self.still()
        self.assertEqual((self.subjects("Trash"), self.subjects("Archive"), self.m.js("win.confirm")), ("", "", None))

    def test_no_answer_is_no_empty_list(self):
        self.inbox("abc")
        self.m.js("win.open(1); 0")
        real = (self.m.bin / "notmuch").read_text()
        self.m.stub("notmuch", "#!/bin/bash\nexit 1\n")
        self.m.js("win.reload(true); 0")
        self.still()
        self.m.stub("notmuch", real)
        self.assertEqual((self.rows(), self.current()), ("abc", "b"))


class Unseen(Base):
    def test_into_an_empty_inbox(self):
        self.m.start()
        self.still()
        self.m.js("seen.shown = false; 0")
        self.mail("a", tags=("+inbox", "+unread"))
        self.m.js("win.reload(true); 0")
        self.m.until("win.messages.length === 1")
        self.still()
        self.assertEqual(self.tagged("tag:unread"), 1)
        self.m.js("seen.shown = true; 0")
        self.m.wait(lambda: self.tagged("tag:unread") == 0, "not marked read once seen")

    def test_archived_on_a_phone(self):
        self.inbox(tags=("+inbox", "+unread"))
        self.go("c")
        self.m.wait(lambda: self.tagged("tag:unread") == 3, "a and c weren't marked read")
        self.still()
        self.m.js("seen.shown = false; 0")
        self.m.notmuch("tag", "-inbox", "id:c@example.com")
        self.m.js("win.reload(true); 0")
        self.m.until("win.messages[0].subject === 'd'")
        self.still()
        self.assertEqual((self.current(), self.tagged("tag:unread")), ("d", 3))


class Invited(Base):
    """The card's answer over a read of its thread, with a stand-in for Calendar."""
    INFO = {"title": "Meeting", "state": "new", "existing": None, "calendars": [], "start": "", "end": "", "method": "REQUEST",
            "reply": {"can": True, "to": "a@example.com", "as": "two@example.org", "answer": ""}}

    def answer(self, reply):
        stub = self.m.app.parent / "bin/nightmail"
        stub.write_text(f"#!/bin/bash\n[[ $1 == invitation ]] || exit 0\n[[ $3 == --reply ]] || {{ echo '{json.dumps(self.INFO)}'; exit; }}\n"
                        f"sleep 1\necho '{json.dumps(reply)}'\n")
        self.mail("a", head="Content-Type: text/calendar; method=REQUEST\n", body=ICS)
        self.m.start()
        self.m.until("win.messages.length === 1 && win.invites.of('a@example.com').info !== null")
        self.m.js("""
            const find = i => { if (i.answers && i.send) return i; for (const c of i.children || []) { const f = find(c); if (f) return f } return null }
            const a = find(reader.contentItem); a.send(a.answers[2]); 0""")
        self.m.js("win.messages = win.messages.map(m => Object.assign({}, m)); 0")     # the thread read again
        self.assertEqual(self.card("a.sending"), "decline")
        self.m.until("!win.invites.of('a@example.com').busy")

    def card(self, what):
        return self.m.js("""
            const find = i => { if (i.answers && i.send) return i; for (const c of i.children || []) { const f = find(c); if (f) return f } return null }
            const a = find(reader.contentItem); """ + what)

    def test_kept(self):
        self.answer({"said": "Declined"})
        self.assertEqual((self.said(), self.card("a.answer")), ("Declined", "DECLINED"))
        self.m.js("win.messages = win.messages.map(m => Object.assign({}, m)); 0")
        time.sleep(0.5)
        self.assertEqual(self.card("a.answer"), "DECLINED")

    def test_why_not(self):
        self.answer({"error": "No way out"})
        self.m.js("win.messages = win.messages.map(m => Object.assign({}, m)); 0")
        time.sleep(0.5)
        self.assertEqual((self.card("a.answer"), self.card("a.card.notice.text")), ("", "No way out"))


if __name__ == "__main__":
    unittest.main()
