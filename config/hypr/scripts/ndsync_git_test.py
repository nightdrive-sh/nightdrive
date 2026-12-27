#!/usr/bin/env python3
"""`nightdrive sync`'s repository (#3359): ndsync_git.py and ndsync.py's merge of two machines' commits in a throwaway
repository. After a criss-cross (two machines that each merged the other's) a change on one side is taken and one on
both is a conflict, as with one base; a commit holding anything but settings files ("..", a script) is never merged or written; a stray file in
the folder isn't committed.

    .github/ci/check.py --test config/hypr/scripts/ndsync_git_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ndsync  # noqa: E402
import ndsync_git as git  # noqa: E402
import ndsync_merge as merge  # noqa: E402


def stop(c, machine, here):
    return None


class RepoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.r = git.Repo(os.path.join(self.tmp, "settings"), "a")
        self.r.init()

    def commit(self, values, parents):
        return self.r.commit(self.r.tree({"bar.json": merge.dumps(values)}), parents, "test")

    def cross(self, o, a1, b1):
        """Two machines' merges of each other's change from o: (a's merge, b's merge)."""
        x = self.commit(o, [])
        a, b = self.commit(a1, [x]), self.commit(b1, [x])
        ma, _ = ndsync.merge_two(self.r, a, b, "b", stop, "a")
        mb, _ = ndsync.merge_two(self.r, b, a, "a", stop, "b")
        self.assertEqual(len(self.r.merge_bases(ma, mb)), 2)
        return ma, mb

    def values(self, commit):
        return json.loads(self.r.blob(self.r.files(commit)["bar.json"]))

    def criss_cross(self):
        x = self.commit({"j": 0, "k": 0}, [])
        a1 = self.commit({"j": 0, "k": 1}, [x])
        b1 = self.commit({"j": 2, "k": 0}, [x])
        ma, _ = ndsync.merge_two(self.r, a1, b1, "b", stop, "a")
        mb, _ = ndsync.merge_two(self.r, b1, a1, "a", stop, "b")
        self.assertEqual(len(self.r.merge_bases(ma, mb)), 2)
        return ma, mb

    def test_a_change_after_a_criss_cross_isnt_taken_back(self):
        ma, mb = self.criss_cross()
        a2 = self.commit({"j": 2, "k": 0}, [ma])        # k back to 0 on a, after both merged
        result, conflicts = ndsync.merge_two(self.r, a2, mb, "b", stop, "a")
        self.assertEqual((self.values(result), conflicts), ({"j": 2, "k": 0}, []))

    def test_a_change_on_both_after_a_criss_cross_is_a_conflict(self):
        ma, mb = self.criss_cross()
        a2 = self.commit({"j": 2, "k": 5}, [ma])
        b2 = self.commit({"j": 2, "k": 6}, [mb])
        result, conflicts = ndsync.merge_two(self.r, a2, b2, "b", stop, "a")
        self.assertIsNone(result)
        self.assertEqual([c.name() for _, _, c in conflicts], ["bar.json › k"])

    def test_a_set_after_a_criss_cross(self):
        ma, mb = self.cross({"hidden": ["a"]}, {"hidden": ["a", "b"]}, {"hidden": ["a", "c"]})
        self.assertNotEqual(self.values(ma), self.values(mb))       # the same set in another order
        a2 = self.commit({"hidden": ["a", "c"]}, [ma])              # b shown again on a
        result, conflicts = ndsync.merge_two(self.r, a2, mb, "b", stop, "a")
        self.assertEqual((sorted(self.values(result)["hidden"]), conflicts), (["a", "c"], []))

    def test_keys_the_bases_disagree_on_conflict_only_when_both_change_them(self):
        ma, mb = self.cross({"color": "violet", "look": "a"}, {"color": "blue", "look": "a"},
                            {"color": "violet", "look": "x"})
        a2 = self.commit({"color": "red", "look": "x"}, [ma])
        result, conflicts = ndsync.merge_two(self.r, a2, mb, "b", stop, "a")
        self.assertEqual((self.values(result), conflicts), ({"color": "red", "look": "x"}, []))

    def test_a_change_after_a_criss_cross_on_one_side_merges(self):
        ma, mb = self.criss_cross()
        a2 = self.commit({"j": 2, "k": 1, "n": 5}, [ma])
        result, conflicts = ndsync.merge_two(self.r, a2, mb, "b", stop, "a")
        self.assertEqual((self.values(result), conflicts), ({"j": 2, "k": 1, "n": 5}, []))

    def other_bundle(self, entries):
        """A bundle from "another machine" whose branch's tree is entries ({name: bytes or a tree id})."""
        o = git.Repo(os.path.join(self.tmp, "other"), "o")
        o.init()
        lines = ""
        for name, v in entries.items():
            if isinstance(v, bytes):
                lines += "100644 blob %s\t%s\n" % (o.text("hash-object", "-w", "--stdin", data=v), name)
            else:
                lines += "040000 tree %s\t%s\n" % (v, name)
        tree = o.text("mktree", data=lines.encode())
        o.git("update-ref", git.BRANCH, o.commit(tree, [], "evil"))
        path = os.path.join(self.tmp, "o.bundle")
        o.bundle(path)
        return o, path

    def test_a_script_in_a_bundle_is_refused(self):
        _, path = self.other_bundle({"bar.json": b"{}\n", "evil.sh": b"#!/bin/sh\n"})
        head = self.r.fetch(path, "o")
        with self.assertRaises(git.GitError):
            self.r.files(head)

    def test_a_path_out_of_the_folder_is_refused(self):
        o, _ = self.other_bundle({})
        inner = o.text("mktree", data=("100644 blob %s\tx.json\n" % o.text("hash-object", "-w", "--stdin",
                                                                        data=b"{}")).encode())
        _, path = self.other_bundle({"..": inner, "bar.json": b"{}\n"})
        try:
            head = self.r.fetch(path, "o")
        except git.GitError:
            return      # fsck refused it: fine too
        with self.assertRaises(git.GitError):
            self.r.files(head)

    def test_a_stray_file_in_the_folder_isnt_committed(self):
        for name in ("bar.json", "my theme.json", "[b]ar.json", "*.json"):     # globs too: never another file
            with open(os.path.join(self.r.path, name), "w") as f:
                f.write("{}\n")
        head = self.r.snapshot(None, "first")
        self.assertEqual(sorted(self.r.files(head)), [".gitignore", "bar.json"])
        out = subprocess.run(["git", "-C", self.r.path, "status", "--porcelain"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0)

    def test_git_never_tidies_in_the_background(self):
        """A fetch's own `git maintenance` ran on after it, and its repack removed the folder the next command had just
        made for an object (#6169). Housekeeping still comes, in tidy(), and is over when that returns."""
        trace = os.path.join(self.tmp, "trace")
        real = self.r.env
        self.r.env = lambda extra=None: dict(real(extra), GIT_TRACE=trace)
        # Due at every fetch: by the packs' sizes, or by their number (an older git)
        self.r.git("config", "gc.autoPackLimit", "1")
        for n in range(3):
            o, path = self.other_bundle({"bar.json": b'{"n": %d}\n' % n})
            self.r.fetch(path, "o%d" % n)
        packs = os.path.join(self.r.path, ".git/objects/pack")
        count = lambda: len([f for f in os.listdir(packs) if f.endswith(".pack")])  # noqa: E731
        self.assertEqual(count(), 3)
        with open(trace) as f:
            out = f.read()
        self.assertIn("git fetch", out)
        self.assertNotIn("git maintenance", out)
        self.assertNotIn("git gc", out)
        self.r.tidy()
        self.assertLess(count(), 3)
        with open(trace) as f:
            self.assertIn("git repack", f.read())
        for n in range(3):
            self.assertTrue(self.r.ref("refs/remotes/o%d/main" % n))


if __name__ == "__main__":
    unittest.main()
