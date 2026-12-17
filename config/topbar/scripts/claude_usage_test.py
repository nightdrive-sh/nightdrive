#!/usr/bin/env python3
"""claude-usage and claude-bar (#4746): the token, the fail path, the cache, --all's merge and what the bar shows of
it. Runs in a throwaway home and XDG_RUNTIME_DIR with a stub curl on PATH: nothing reaches Anthropic.
Run with `.github/ci/check.py --test config/topbar/scripts/claude_usage_test.py`."""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
USAGE = str(HERE / "claude-usage")
BAR = str(HERE / "claude-bar")
TOKEN = "sk-test-not-a-real-token"     # gitleaks:allow (made up for the stub)

# The stub answers as Anthropic's usage endpoint does, and keeps its argv and stdin to look at
CURL = """#!/bin/bash
printf '%s\\n' "$@" > "$STUB_DIR/argv"
cat > "$STUB_DIR/stdin"
echo x >> "$STUB_DIR/calls"
[[ -f $STUB_DIR/fail ]] && exit 22
cat "$STUB_DIR/answer"
"""


def answer(session=47, weekly=12, resets="2099-01-01T00:00:00.123456+00:00"):
    return {"limits": [
        {"kind": "session", "percent": session, "resets_at": resets, "scope": {}},
        {"kind": "weekly_all", "percent": weekly, "resets_at": resets, "scope": {}},
        {"kind": "weekly_model", "percent": 3, "resets_at": resets, "scope": {"model": {"display_name": "Opus"}}}]}


@unittest.skipUnless(shutil.which("jq") and shutil.which("flock"), "needs jq and flock")
class Usage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.stub = self.home / "stub"
        self.stub.mkdir()
        (self.stub / "curl").write_text(CURL)
        (self.stub / "curl").chmod(0o755)
        run = self.home / "run"
        run.mkdir(mode=0o700)
        self.env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(run), STUB_DIR=str(self.stub),
                        XDG_STATE_HOME=str(self.home / "state"), PATH=f"{self.stub}:{os.environ['PATH']}")
        for k in ("XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR"):
            self.env.pop(k, None)
        self.cache_dir = run / "nightdrive"
        self.answer()

    def tearDown(self):
        self.tmp.cleanup()

    def answer(self, **kw):
        (self.stub / "answer").write_text(json.dumps(answer(**kw)))

    def sign_in(self, d=".claude", expires=None, plan="max"):
        d = self.home / d
        d.mkdir(parents=True, exist_ok=True)
        exp = int(time.time() * 1000) + 3600_000 if expires is None else expires
        (d / ".credentials.json").write_text(json.dumps(
            {"claudeAiOauth": {"accessToken": TOKEN, "expiresAt": exp, "subscriptionType": plan}}))

    def usage(self, *args):
        r = subprocess.run([USAGE, *args], env=self.env, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def calls(self):
        f = self.stub / "calls"
        return len(f.read_text().split()) if f.exists() else 0

    def age_cache(self, account="default"):
        # Older than its two minutes: the next call asks again
        f = self.cache_dir / f"claude-usage-{account}.json"
        os.utime(f, (time.time() - 600, time.time() - 600))

    def bar(self, mode=0, n=1):
        state = self.home / "state/nightdrive"
        state.mkdir(parents=True, exist_ok=True)
        (state / ("claude-bar-mode" + (f"-{n}" if n > 1 else ""))).write_text(f"{mode}\n")
        r = subprocess.run([BAR, "status", str(n)], env=self.env, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    # --- claude-usage ---

    def test_windows_and_the_token_off_the_command_line(self):
        self.sign_in()
        got = self.usage()
        self.assertEqual(got["plan"], "max")
        self.assertNotIn("error", got)
        self.assertEqual([(w["key"], w["percent"], w["model"]) for w in got["windows"]],
                         [("session", 47, None), ("weekly", 12, None), ("model", 3, "Opus")])
        # The token goes on stdin, never in argv (which any user can read in /proc)
        self.assertNotIn(TOKEN, (self.stub / "argv").read_text())
        self.assertIn(f"Authorization: Bearer {TOKEN}", (self.stub / "stdin").read_text())

    def test_cached_for_two_minutes(self):
        self.sign_in()
        self.usage()
        self.answer(session=60)
        self.assertEqual(self.usage()["windows"][0]["percent"], 47)
        self.assertEqual(self.calls(), 1)
        self.age_cache()
        self.assertEqual(self.usage()["windows"][0]["percent"], 60)
        self.assertEqual(self.calls(), 2)

    def test_not_signed_in(self):
        got = self.usage()
        self.assertEqual(got["error"], "Not signed in to Claude Code")
        self.assertEqual(self.calls(), 0)

    def test_expired_keeps_the_last_numbers_with_an_error(self):
        self.sign_in()
        self.usage()
        self.age_cache()
        self.sign_in(expires=1000)
        got = self.usage()
        self.assertIn("Sign-in expired", got["error"])
        self.assertEqual(got["windows"][0]["percent"], 47)
        self.assertEqual(self.calls(), 1)

    def test_a_failed_request(self):
        self.sign_in()
        (self.stub / "fail").touch()
        self.assertEqual(self.usage()["error"], "Usage request failed")

    def test_all_in_the_accounts_order(self):
        self.sign_in(".claude", plan="max")
        self.sign_in(".claude-work", plan="team")
        got = self.usage("--all")
        self.assertEqual([(a["account"], a["plan"]) for a in got], [("default", "max"), ("work", "team")])

    # --- claude-bar ---

    def test_bar_modes(self):
        self.sign_in()
        self.assertEqual(self.bar(0), {"icon": "bot", "text": "47%", "class": ""})
        self.assertEqual(self.bar(1), {"icon": "bot", "text": "12%", "class": ""})
        self.assertEqual(self.bar(2), {"icon": "bot-bar@47", "text": "", "class": ""})
        self.assertEqual(self.bar(3)["icon"], "bot-bar@12")
        self.assertEqual(self.bar(5), {"icon": "bot", "text": "", "class": ""})

    def test_bar_near_the_limit(self):
        self.sign_in()
        self.answer(session=97, weekly=93)
        self.assertEqual(self.bar(0)["class"], "critical")
        self.assertEqual(self.bar(1)["class"], "warning")

    def test_bar_without_numbers_is_dimmed(self):
        self.assertEqual(self.bar(0), {"icon": "bot", "text": "", "class": "off"})

    def test_bar_stale_when_not_fetched_now(self):
        # The review's repro: an expired sign-in over a cached 97 % was shown red as if current
        self.sign_in()
        self.answer(session=97)
        self.usage()
        self.age_cache()
        self.sign_in(expires=1000)
        self.assertEqual(self.bar(0), {"icon": "bot", "text": "97%", "class": "stale"})

    def test_bar_stale_after_the_window_reset(self):
        self.sign_in()
        self.answer(session=97, resets="2026-11-01T00:00:00.5+00:00")
        self.usage()
        self.age_cache()
        self.sign_in(expires=1000)
        self.assertEqual(self.bar(0), {"icon": "bot", "text": "", "class": "stale"})

    def test_bar_counts_sessions_from_the_shared_cache(self):
        # Mode 4 reads what the bar's own scan keeps (cached claude-sessions) instead of scanning again
        self.sign_in()
        d = self.cache_dir / "cached"
        d.mkdir(parents=True)
        now_us = int(time.time() * 1_000_000)
        sessions = [{"account": "default"}, {"account": "default"}, {"account": "work"}]
        (d / "claude-sessions").write_text(f"{now_us}\n{json.dumps(sessions)}\n")
        self.assertEqual(self.bar(4), {"icon": "bot", "text": "2", "class": ""})


if __name__ == "__main__":
    unittest.main()
