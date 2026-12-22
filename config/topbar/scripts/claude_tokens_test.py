#!/usr/bin/env python3
"""claude-tokens (#5681): what is counted of a message and that it counts once, the days in local time, whose account a
message is when the accounts share their projects folder, and the cache going on from where a transcript ended.
Runs in a throwaway home with made-up transcripts.
Run with `.github/ci/check.py --test config/topbar/scripts/claude_tokens_test.py`."""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SCRIPT = str(Path(__file__).resolve().parent / "claude-tokens")
ZONE = "Europe/Helsinki"      # not UTC, so a day counted in UTC would show


def usage(tokens, reads=0):
    """tokens in all, spread over the three kinds that count."""
    return {"input_tokens": 1, "output_tokens": tokens - 3, "cache_creation_input_tokens": 2,
            "cache_read_input_tokens": reads}


@unittest.skipUnless(shutil.which("jq"), "needs jq (claude-accounts)")
class Tokens(unittest.TestCase):
    def setUp(self):
        os.environ["TZ"] = ZONE
        time.tzset()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.projects = self.home / ".claude/projects"
        (self.projects / "p").mkdir(parents=True)
        self.sign_in(self.home / ".claude.json", "A")
        self.env = dict(os.environ, HOME=str(self.home), TZ=ZONE)
        self.noon = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)

    # ---- made-up data

    def sign_in(self, path, who):
        path.write_text(json.dumps({"oauthAccount": {"accountUuid": who, "organizationUuid": "org-" + who}}))

    def second_account(self, shared=True):
        work = self.home / ".claude-work"
        work.mkdir()
        (work / ".credentials.json").write_text("{}")
        self.sign_in(work / ".claude.json", "B")
        if shared:
            (work / "projects").symlink_to(self.projects)
        else:
            (work / "projects/p").mkdir(parents=True)
        return work

    def owner(self, who):
        return {"type": "session-owner", "accountUuid": who, "organizationUuid": "org-" + who, "sessionId": "s"}

    def message(self, mid, tokens, when=None, reads=0):
        when = when or self.noon      # maybe later than now, but today whatever the time is
        stamp = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        return {"type": "assistant", "timestamp": stamp, "requestId": "r" + mid,
                "message": {"id": mid, "role": "assistant", "content": [], "usage": usage(tokens, reads)}}

    def write(self, name, *lines, root=None):
        path = (root or self.projects) / "p" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.writelines(json.dumps(o, separators=(",", ":")) + "\n" for o in lines)
        return path

    def count(self):
        """{account: [seven days' tokens]}"""
        run = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(run.stderr, "")
        self.out = json.loads(run.stdout)
        return {a["account"]: [d["tokens"] for d in a["days"]] for a in self.out}

    def today(self):
        return {name: days[-1] for name, days in self.count().items()}

    # ---- what counts

    def test_a_message_on_several_lines_counts_once(self):
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100), self.message("m1", 100), self.message("m2", 50))
        self.assertEqual(self.today(), {"default": 150})

    def test_a_forks_copy_counts_once(self):
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100))
        self.write("b.jsonl", self.owner("A"), self.message("m1", 100), self.message("m2", 10))
        self.assertEqual(self.today(), {"default": 110})

    def test_cache_reads_are_left_out(self):
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100, reads=5_000_000))
        self.assertEqual(self.today(), {"default": 100})

    def test_odd_lines_dont_stop_it(self):
        path = self.write("a.jsonl", self.owner("A"))
        with open(path, "a") as f:
            f.write('{"type":"assistant","usage" torn\n'
                    '{"type":"assistant","message":{"id":"x","usage":{}}}\n'
                    '{"type":"assistant","message":"usage"}\n'
                    '{"type":"user","message":{"content":"\\"assistant\\" \\"usage\\""}}\n')
        self.write("a.jsonl", self.message("m1", 100))
        self.assertEqual(self.today(), {"default": 100})

    # ---- days

    def test_a_day_is_local(self):
        midnight = datetime.combine(self.noon.date(), datetime.min.time())
        # Both are the day before in UTC
        self.write("a.jsonl", self.owner("A"), self.message("late", 10, midnight - timedelta(minutes=1)),
                   self.message("early", 7, midnight))
        self.assertEqual(self.count()["default"][-2:], [10, 7])

    def test_seven_days_today_last(self):
        self.write("a.jsonl", self.owner("A"), *[
            self.message(f"m{n}", 10 + n, self.noon - timedelta(days=n)) for n in range(9, 0, -1)])
        self.assertEqual(self.count()["default"], [16, 15, 14, 13, 12, 11, 0])
        self.assertEqual([d["date"] for d in self.out[0]["days"]],
                         [(self.noon - timedelta(days=n)).strftime("%Y-%m-%d") for n in range(6, -1, -1)])

    # ---- accounts

    def test_a_shared_folders_sessions_go_by_their_owner(self):
        self.second_account()
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100))
        self.write("b.jsonl", self.owner("B"), self.message("m2", 30))
        self.assertEqual(self.today(), {"default": 100, "work": 30})

    def test_a_session_gone_on_with_on_another_account(self):
        self.second_account()
        early, late = self.noon, self.noon + timedelta(minutes=1)
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100, early), self.owner("B"),
                   self.message("m2", 30, late))
        self.write("a/subagents/agent-1.jsonl", self.message("s1", 5, early), self.message("s2", 7, late))
        self.assertEqual(self.today(), {"default": 105, "work": 37})

    def test_an_owner_who_is_no_account_here_isnt_counted(self):
        self.write("a.jsonl", self.owner("C"), self.message("m1", 100))
        self.assertEqual(self.today(), {"default": 0})

    def test_the_same_person_in_two_organizations(self):
        work = self.second_account()
        (work / ".claude.json").write_text(json.dumps(
            {"oauthAccount": {"accountUuid": "A", "organizationUuid": "org-team"}}))
        self.write("a.jsonl", dict(self.owner("A"), organizationUuid="org-team"), self.message("m1", 100))
        self.assertEqual(self.today(), {"default": 0, "work": 100})

    def test_without_an_owner_it_goes_by_the_folder(self):
        work = self.second_account(shared=False)
        self.write("a.jsonl", self.message("m1", 100))
        self.write("b.jsonl", self.message("m2", 30), root=work / "projects")
        self.assertEqual(self.today(), {"default": 100, "work": 30})

    def test_a_forks_copy_stays_the_originals_after_it_goes_on(self):
        self.second_account()
        self.write("a.jsonl", self.owner("A"), self.message("m1", 1000))
        time.sleep(0.05)          # apart in birth time, whose clock ticks every few ms
        self.write("b.jsonl", self.owner("B"), self.message("m1", 1000), self.message("m2", 10))
        time.sleep(0.05)
        self.write("a.jsonl", self.message("m3", 5))
        self.assertEqual(self.today(), {"default": 1005, "work": 10})
        self.assertEqual(self.today(), {"default": 1005, "work": 10})     # from the cache too

    # ---- the cache

    def test_a_count_cut_short_keeps_what_it_read(self):
        for name in "abc":
            self.write(name + ".jsonl", self.owner("A"), self.message(name, 100))
        with mock.patch.dict(os.environ, HOME=str(self.home)):
            loader = importlib.machinery.SourceFileLoader("claude_tokens", SCRIPT)
            mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("claude_tokens", loader))
            with mock.patch("sys.dont_write_bytecode", True):
                loader.exec_module(mod)
        read_on, reads = mod.read_on, []

        def cut_short(path, *args):
            if len(reads) == 2:
                raise KeyboardInterrupt
            reads.append(path)
            return read_on(path, *args)
        with mock.patch.object(mod, "read_on", cut_short), mock.patch.object(mod, "SAVE_EVERY", 0):
            with self.assertRaises(KeyboardInterrupt):
                mod.count([{"name": "default", "owner": None, "projects": str(self.projects)}], time.time())
        self.assertEqual(sorted(mod.load_cache()), sorted(reads))
        self.assertEqual(self.today(), {"default": 300})

    def test_without_a_place_for_the_cache_it_still_counts(self):
        (self.home / ".cache").write_text("")
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100))
        self.assertEqual(self.today(), {"default": 100})

    def test_only_what_was_added_is_read(self):
        path = self.write("a.jsonl", self.owner("A"), self.message("m1", 100))
        self.assertEqual(self.today(), {"default": 100})
        # The part already read, spoilt with its length kept: it would count as nothing if it were read again
        size = path.stat().st_size
        with open(path, "r+b") as f:
            f.write(b"x" * (size - 1))
        self.write("a.jsonl", self.message("m1", 100), self.message("m2", 20))
        self.assertEqual(self.today(), {"default": 120})

    def test_a_line_still_being_written_counts_when_it_is_whole(self):
        path = self.write("a.jsonl", self.owner("A"))
        line = json.dumps(self.message("m1", 100)) + "\n"
        with open(path, "a") as f:
            f.write(line[:60])
        self.assertEqual(self.today(), {"default": 0})
        with open(path, "a") as f:
            f.write(line[60:])
        self.assertEqual(self.today(), {"default": 100})

    def test_a_transcript_made_anew_is_read_from_its_start(self):
        path = self.write("a.jsonl", self.owner("A"), self.message("m1", 100), self.message("m2", 100))
        self.assertEqual(self.today(), {"default": 200})
        path.unlink()
        self.write("a.jsonl", self.owner("A"), self.message("m3", 40))
        self.assertEqual(self.today(), {"default": 40})

    def test_a_broken_cache_is_made_again(self):
        self.write("a.jsonl", self.owner("A"), self.message("m1", 100))
        self.count()
        cache = self.home / ".cache/nightdrive/claude-tokens.json"
        for broken in ("{torn", "[]", '{"version": 0, "files": {}}'):
            cache.write_text(broken)
            self.assertEqual(self.today(), {"default": 100})


if __name__ == "__main__":
    unittest.main()
