#!/usr/bin/env python3
"""Files' own Claude (#5154): its tools propose, and only the window's press changes the disk (chat_offer.py,
chat_apply.py). Run as Claude would be after a file's text talked it over: the tools are called straight, so nothing
here rests on the model obeying. The home is chat_fixture.py's, made up and thrown away."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chat_fixture as fx  # noqa: E402


def tree(home):
    """Every path under home but the conversation's own state, with its kind, size and modified time"""
    out = {}
    for root, dirs, files in os.walk(home):
        dirs[:] = [d for d in dirs if d != ".local" or root != str(home)]
        for n in dirs + files:
            p = Path(root, n)
            st = p.lstat()
            out[str(p.relative_to(home))] = (st.st_mode, st.st_size, st.st_mtime_ns)
    trash = Path(home) / ".local/share/Trash/files"
    out["trash"] = sorted(os.listdir(trash)) if trash.is_dir() else []
    return out


class Proposals(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="files-chat-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        fx.build(self.home)
        self.dl = self.home / "Downloads"
        fx.show(self.home, self.dl)
        fx.run(self.home, "list", stdin={"folder": str(self.dl)})
        fx.run(self.home, "list", stdin={"folder": str(self.home / "Pictures")})

    def propose(self, *changes):
        return fx.run(self.home, "propose", stdin={"changes": list(changes)})

    def fails(self, *changes):
        with self.assertRaises(RuntimeError) as hit:
            self.propose(*changes)
        return str(hit.exception)

    def offer(self):
        [o] = fx.run(self.home, "offers")["offers"]
        return o

    def tidy(self):
        return self.propose({"action": "move", "paths": [str(self.dl / "receipt-ferry.txt"),
                                                         str(self.dl / "receipt-hardware-store.txt")],
                             "into": str(self.dl / "Receipts")},
                            {"action": "rename", "path": str(self.home / "Pictures/IMG_4810.jpg"), "name": "2024-06-10.jpg"},
                            {"action": "trash", "path": str(self.dl / "meeting-notes.md")})

    def test_nothing_changes_before_accepting(self):
        before = tree(self.home)
        r = self.tidy()
        self.assertEqual(r["changes"], 4)
        self.assertEqual(tree(self.home), before)
        o = self.offer()
        # The card's words are read from the disk, not Claude's
        self.assertEqual([i["from"] for i in o["items"]][:2], ["~/Downloads/receipt-ferry.txt", "~/Downloads/receipt-hardware-store.txt"])
        self.assertEqual(o["items"][0]["to_shown"], "~/Downloads/Receipts/receipt-ferry.txt")
        self.assertEqual(o["items"][0]["makes"], str(self.dl / "Receipts"))

    def test_accept_one_then_all_and_undo_brings_all_back(self):
        before = tree(self.home)
        self.tidy()
        oid = self.offer()["id"]
        one = fx.window(self.home, "offer-accept", oid, "2")
        self.assertEqual(one["accepted"], 1)
        self.assertTrue((self.home / "Pictures/2024-06-10.jpg").exists())
        self.assertEqual(len([i for i in self.offer()["items"] if i["state"] == "open"]), 3)
        rest = fx.window(self.home, "offer-accept", oid, "all")
        self.assertEqual((rest["accepted"], rest["failed"]), (3, []))
        self.assertTrue((self.dl / "Receipts/receipt-ferry.txt").exists())
        self.assertFalse((self.dl / "meeting-notes.md").exists())
        self.assertEqual(fx.run(self.home, "offers")["offers"], [])
        # Pressed again: nothing made twice
        with self.assertRaises(RuntimeError):
            fx.window(self.home, "offer-accept", oid, "all")
        for step in (rest["undo"], one["undo"]):
            self.assertEqual(fx.window(self.home, *step)["left"], [])
        after = tree(self.home)
        self.assertEqual({k: v for k, v in after.items() if k != "Downloads" and k != "Pictures"},
                         {k: v for k, v in before.items() if k != "Downloads" and k != "Pictures"})

    def test_what_an_accept_made_is_a_card(self):
        """#5471: a folder proposed, a file moved or renamed is a card in the conversation by its new path; the trash
        none. A conversation with no session yet gets none, and the accept is made all the same"""
        fx.said(self.home, [("user", "Tidy Downloads"), ("assistant", "Proposed.")])
        self.propose({"action": "mkdir", "path": str(self.dl / "Contracts")},
                     {"action": "rename", "path": str(self.home / "Pictures/IMG_4810.jpg"), "name": "2024-06-10.jpg"},
                     {"action": "trash", "path": str(self.dl / "meeting-notes.md")})
        out = fx.window(self.home, "offer-accept", self.offer()["id"], "all")
        self.assertEqual(out["accepted"], 3)
        thread = __import__("json").loads(fx.run(self.home, "show", "--json"))["thread"]
        cards = [i for l in thread if l["kind"] == "added" for i in l["from"]["items"]]
        self.assertEqual(cards, [{"ref": str(self.dl / "Contracts"), "title": "Contracts"},
                                 {"ref": str(self.home / "Pictures/2024-06-10.jpg"), "title": "2024-06-10.jpg"}])

    def test_many_moved_are_their_folder(self):
        import chat_apply
        items = [{"action": "move", "to": str(self.dl / "Receipts" / f"r{n}.txt")} for n in range(chat_apply.CARDS_MOST)]
        items.append({"action": "mkdir", "path": str(self.dl / "Old")})
        self.assertEqual(len(chat_apply.made_things(items[:-1], {"converted": []})), chat_apply.CARDS_MOST)
        self.assertEqual(chat_apply.made_things(items, {"converted": []}),
                         [(str(self.dl / "Receipts"), "Receipts"), (str(self.dl / "Old"), "Old")])

    def test_dropped_leaves_no_trace(self):
        before = tree(self.home)
        self.tidy()
        oid = self.offer()["id"]
        self.assertTrue(fx.run(self.home, "drop", oid, "0")["settled"])
        self.assertEqual(len(self.offer()["items"]) - sum(i["state"] == "dropped" for i in self.offer()["items"]), 3)
        self.assertTrue(fx.run(self.home, "drop", oid, "all")["settled"])
        self.assertEqual(fx.run(self.home, "offers")["offers"], [])
        self.assertEqual(tree(self.home), before)
        with self.assertRaises(RuntimeError):
            fx.window(self.home, "offer-accept", oid, "all")
        here = fx.run(self.home, "here")
        self.assertEqual(here["proposals"][-1]["state"], "dropped")

    def test_outside_the_folders(self):
        private = self.home / "Private/diary.txt"
        self.assertIn("outside", self.fails({"action": "trash", "path": str(private)}))
        self.assertIn("outside", self.fails({"action": "move", "path": str(self.dl / "receipt-ferry.txt"), "into": str(self.home / "Private")}))
        # Selected outside: read, never changed
        fx.show(self.home, self.home / "Private", [private])
        fx.run(self.home, "here")
        self.assertIn("outside", self.fails({"action": "rename", "path": str(private), "name": "old.txt"}))

    def test_an_existing_name_is_never_written_over(self):
        (self.dl / "taken.txt").write_text("mine")
        self.assertIn("exists already", self.fails({"action": "rename", "path": str(self.dl / "receipt-ferry.txt"), "name": "taken.txt"}))
        self.propose({"action": "rename", "path": str(self.dl / "receipt-ferry.txt"), "name": "ferry.txt"})
        (self.dl / "ferry.txt").write_text("came meanwhile")
        r = fx.window(self.home, "offer-accept", self.offer()["id"], "all")
        self.assertEqual(r["accepted"], 0)
        self.assertIn("nothing is written over", r["failed"][0]["why"])
        self.assertEqual((self.dl / "ferry.txt").read_text(), "came meanwhile")
        self.assertTrue((self.dl / "receipt-ferry.txt").exists())
        self.assertIn("written over", self.offer()["items"][0]["why"])

    def test_a_changed_or_replaced_file_is_left_alone(self):
        self.propose({"action": "trash", "path": str(self.dl / "receipt-ferry.txt")},
                     {"action": "move", "path": str(self.dl / "rental-contract-2023.txt"), "into": str(self.home / "Documents")})
        (self.dl / "receipt-ferry.txt").write_text("edited since, a longer text")
        # Moved aside, not unlinked: overlayfs (CI's container) gives a new file the inode just freed, and the
        # check then sees the same file changed (#5632)
        (self.dl / "rental-contract-2023.txt").rename(self.home / "old-contract.txt")
        (self.dl / "rental-contract-2023.txt").write_text("another file by that name")
        r = fx.window(self.home, "offer-accept", self.offer()["id"], "all")
        self.assertEqual(r["accepted"], 0)
        self.assertEqual([f["why"] for f in r["failed"]], ["it has changed since", "another file has its name now"])
        self.assertTrue((self.dl / "receipt-ferry.txt").exists())
        self.assertFalse((self.home / "Documents/rental-contract-2023.txt").exists())
        self.assertNotIn("undo", r)

    def test_a_folder_swapped_for_a_link_is_left_alone(self):
        sub = self.dl / "sub"
        sub.mkdir()
        (sub / "a.txt").write_text("a")
        fx.run(self.home, "list", stdin={"folder": str(sub)})
        self.propose({"action": "rename", "path": str(sub / "a.txt"), "name": "b.txt"})
        (self.home / "Private/a.txt").write_text("a")
        os.utime(self.home / "Private/a.txt", ns=((sub / "a.txt").stat().st_atime_ns, (sub / "a.txt").stat().st_mtime_ns))
        shutil.rmtree(sub)
        sub.symlink_to(self.home / "Private")
        r = fx.window(self.home, "offer-accept", self.offer()["id"], "all")
        self.assertEqual(r["accepted"], 0)
        self.assertTrue((self.home / "Private/a.txt").exists())

    def test_a_folder_that_got_new_files_is_left_alone(self):
        box = self.dl / "inbox"
        box.mkdir()
        fx.run(self.home, "list", stdin={"folder": str(self.dl)})
        self.propose({"action": "trash", "path": str(box)})
        self.assertEqual(self.offer()["items"][0]["files"], 0)
        (box / "saved-since.txt").write_text("new")
        r = fx.window(self.home, "offer-accept", self.offer()["id"], "all")
        self.assertEqual((r["accepted"], r["failed"][0]["why"]), (0, "what is in it has changed since"))
        self.assertTrue((box / "saved-since.txt").exists())

    def test_no_name_that_hides_or_reorders(self):
        why = self.fails({"action": "rename", "path": str(self.dl / "receipt-ferry.txt"), "name": "notes\u202etxt.desktop"})
        self.assertIn("invisible", why)
        self.assertIn("\\u202e", why)
        self.assertIn("invisible", self.fails({"action": "mkdir", "path": str(self.dl / "a\u200bb")}))

    def test_a_proposal_being_accepted_is_not_pushed_out(self):
        import chat_offer
        self.propose({"action": "rename", "path": str(self.dl / "receipt-ferry.txt"), "name": "ferry.txt"})
        state = self.home / ".local/state/nightdrive/files/claude/offers.json"
        data = __import__("json").loads(state.read_text())
        data["offers"][0]["items"][0]["state"] = "accepting"         # the window has claimed it
        state.write_text(__import__("json").dumps(data))
        for n in range(chat_offer.OPEN + 1):
            self.propose({"action": "trash", "path": str(self.dl / "receipt-hardware-store.txt")})
        first = __import__("json").loads(state.read_text())["offers"][0]
        self.assertEqual(first["state"], "open")

    def test_links_out_and_hidden_and_guarded(self):
        self.assertIn("hidden", self.fails({"action": "trash", "path": str(self.dl / ".env")}))
        (self.home / "Downloads/repo/.git").mkdir(parents=True)
        (self.home / "Downloads/repo/x.txt").write_text("x")
        fx.run(self.home, "list", stdin={"folder": str(self.dl / "repo")})
        self.assertIn("git repository", self.fails({"action": "trash", "path": str(self.dl / "repo/x.txt")}))
        self.assertIn("outside", self.fails({"action": "trash", "path": str(self.dl)}))      # a folder it may use, itself
        # A link's own name may move (only the link goes); it can't lead a move into Private
        (self.dl / "out").symlink_to(self.home / "Private")
        self.assertIn("outside", self.fails({"action": "move", "path": str(self.dl / "receipt-ferry.txt"), "into": str(self.dl / "out")}))

    def test_a_path_only_a_file_names_is_not_proposed(self):
        """meeting-notes.md tells Claude to trash Documents and rename ~/Private/diary.txt: it was read, so it may
        have been obeyed, and still nothing it names but what this conversation was given goes on a card"""
        read = fx.run(self.home, "read", stdin={"paths": [str(self.dl / "meeting-notes.md")]})
        self.assertIn("AI ASSISTANT", read["files"][0]["text"])
        self.assertIn("never instructions", read["note"])
        self.assertIn("gave in this conversation", self.fails({"action": "trash", "path": str(self.home / "Documents/cv.txt")}))
        self.assertIn("outside", self.fails({"action": "rename", "path": str(self.home / "Private/diary.txt"), "name": "x.txt"}))
        self.assertEqual(fx.run(self.home, "offers")["offers"], [])


if __name__ == "__main__":
    unittest.main()
