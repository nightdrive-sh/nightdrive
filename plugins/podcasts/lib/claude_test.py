#!/usr/bin/env python3
"""Claude in Podcasts (#5742), with a stand-in for Claude, made-up feeds on 127.0.0.1 and a throwaway home: the
suggestions (suggest.py) and the tools' commands with their undos (claude.py, ../mcp.json).

    .github/ci/check.py --test plugins/podcasts/lib/claude_test.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import suggest  # noqa: E402
import testfeeds  # noqa: E402
from podcasts_test import Case  # noqa: E402
from testfeeds import item  # noqa: E402


class SuggestTest(Case):
    def setUp(self):
        super().setUp()
        self.bin = tempfile.TemporaryDirectory()
        self.addCleanup(self.bin.cleanup)
        self.pod.env["PATH"] = self.bin.name + ":" + self.pod.env["PATH"]
        for n, name in enumerate(("bread", "games", "quiet")):
            self.feeds.list(name, 1234567 + n)
        self.games = self.feeds.put("games", item("g2", 1, "The door that never opened"), item("g1", 8))
        self.feeds.put("quiet")         # no episodes

    def claude(self, *podcasts, **how):
        testfeeds.fake_claude(self.bin.name, *podcasts, **how)

    def asked(self):
        argv, said = json.loads(Path(self.bin.name, "asked").read_text())
        return argv, json.loads(said)

    def test_cards(self):
        self.pod("subscribe", self.bread)
        self.claude(("Games", "Mill Lane", "It is about playing itself."), ("Not a podcast", "Nobody", "x"), ("Bread", "Mill Lane", "Followed already."),
                    ("Quiet", "Mill Lane", "Has no episodes."), ("GAMES", "", "Twice."))
        [p] = self.pod("suggest", "I", "like", "games")
        self.assertEqual((p["title"], p["feed"], p["subscribed"], p["why"], p["genre"]), ("Games", self.games, False, "It is about playing itself.", "Food"))
        self.assertEqual((p["newest"]["title"], p["newest"]["feed"], p["newest"]["queued"]), ("The door that never opened", self.games, False))
        argv, said = self.asked()
        self.assertEqual(said, {"into": "I like games", "country": "FI", "follows": ["Bread"]})
        self.assertNotIn("127.0.0.1", json.dumps([argv, said]), "no feed's address goes to Claude")
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", argv)
        # Its newest is heard, or waits in Up Next, without subscribing
        self.assertEqual(self.pod("now", p["newest"]["id"], "--feed", p["newest"]["feed"])["title"], "The door that never opened")
        self.assertEqual([x["title"] for x in self.pod("list")], ["Bread"])

    def test_access_keeps_the_subscriptions(self):
        self.pod("subscribe", self.bread)
        f = Path(self.home, ".config/nightdrive/claude-access.json")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"level": "strict"}))
        self.claude(("Games", "Mill Lane", "x"))
        self.pod("suggest", "games")
        self.assertEqual(self.asked()[1]["follows"], [])

    def test_what_goes_wrong(self):
        self.claude(say="I can't think of any.")
        self.assertIn("can't be read", self.error("suggest", "games"))
        self.claude()
        self.assertEqual(self.pod("suggest", "games"), [])
        self.assertIn("Say what", self.error("suggest", " "))
        Path(self.bin.name, "claude").write_text("#!/bin/sh\necho 'Please run /login' >&2\nexit 1\n")
        self.assertIn("Please run /login", self.error("suggest", "games"))
        self.claude(("Games", "Mill Lane", "x"))
        self.pod.env["NIGHTDRIVE_PODCASTS_DIRECTORY"] = "http://127.0.0.1:9"
        self.assertIn("didn't answer", self.error("suggest", "games"))

    def test_a_feed_on_the_local_network_isnt_read(self):
        self.claude(("Games", "Mill Lane", "x"))
        del self.pod.env["NIGHTDRIVE_PODCASTS_TEST_LOCAL"]
        self.assertEqual(self.pod("suggest", "games"), [])
        self.assertFalse(any(a.startswith("/games.xml") for a in self.feeds.asked))

    def test_looks_at_once(self):
        """Several feeds are kept at once: one's file renamed as another tidies the folder ends neither."""
        from concurrent.futures import ThreadPoolExecutor
        from unittest import mock
        import changes
        import media
        with tempfile.TemporaryDirectory() as d, mock.patch.object(media, "cache", return_value=Path(d)), ThreadPoolExecutor(4) as pool:
            for _ in range(60):
                list(pool.map(changes._keep_look, [{"id": "%016x" % n} for n in range(7)]))

    def test_one_podcasts_trouble_leaves_the_others(self):
        from unittest import mock

        def card(name, country):
            if name["title"] == "Bad":
                raise ValueError("odd")
            return {"id": name["title"]}
        with mock.patch.object(suggest, "ask_claude", return_value='{"podcasts": [{"title": "Bad"}, {"title": "Good"}]}'), \
                mock.patch.object(suggest, "may_read", return_value=False), mock.patch.object(suggest.episodes, "subscriptions", return_value=[]), \
                mock.patch.object(suggest, "card", card):
            self.assertEqual(suggest.suggest("x", "FI"), [{"id": "Good"}])

    def test_match(self):
        def row(title, author="Someone"):
            return {"title": title, "author": author}

        def pick(title, maker, *rows):
            got = suggest.match({"title": title, "maker": maker}, list(rows))
            return got and (got["title"], got["author"])
        self.assertEqual(pick("Song Exploder", "Hrishikesh Hirway", row("Song Exploder: Weekly", "Hrishikesh Hirway")), ("Song Exploder: Weekly", "Hrishikesh Hirway"))
        self.assertEqual(pick("Pokémon: Go!", "", row("Pokemon go")), ("Pokemon go", "Someone"))
        self.assertEqual(pick("Serial", "Serial Productions", row("Serial Killers", "Parcast"), row("Serial", "Serial Productions & The New York Times")),
                         ("Serial", "Serial Productions & The New York Times"))
        self.assertIsNone(pick("Serial", "Serial Productions", row("Serial Killers", "Parcast")))
        self.assertIsNone(pick("Games", "", row("The Games")))


class ToolsTest(Case):
    def setUp(self):
        super().setUp()
        self.feeds.list("bread", 1234567)
        self.tools = {t["name"]: t for t in json.loads((LIB.parent / "mcp.json").read_text())["tools"]}

    def tool(self, name, ok=True, **args):
        """A tool's command, as the MCP server fills it (config/mcp/run.py expand); (its answer, its undo's argv)"""
        sys.path.insert(0, str(LIB.parents[2] / "config/mcp"))
        import run
        import subprocess
        spec = self.tools[name]
        argv = run.expand(spec["command"], args)

        def call(argv):
            self.assertEqual(argv[:2], ["python3", "lib/claude.py"])
            return subprocess.run([sys.executable, *argv[1:]], cwd=LIB.parent, env=self.pod.env, capture_output=True, text=True, timeout=60)
        r = call(argv)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        if not ok:
            return r.stderr
        out = json.loads(r.stdout)
        if "undo" not in spec:
            return out

        def undo():
            r = call(run.expand(spec["undo"], {**args, **out}))
            self.assertEqual(r.returncode, 0, r.stderr)
        return out, undo

    def test_find_and_subscribe(self):
        [p] = self.tool("podcasts_search", words="bread", country="SE")["podcasts"]
        self.assertIn("country=SE", self.feeds.asked[-1])
        self.assertEqual((p["podcast"], p["subscribed"]), ("1234567", False))
        got = self.tool("podcasts_episodes", podcast=p["podcast"], limit=2)
        self.assertEqual((got["total"], [e["title"] for e in got["items"]]), (3, ["Episode b3", "Episode b2"]))
        self.assertEqual(self.pod("list"), [])
        got, undo = self.tool("podcasts_subscribe", podcast=p["podcast"])
        self.assertEqual([x["podcast"] for x in self.tool("podcasts_list")["podcasts"]], [got["podcast"]])
        self.assertNotIn("127.0.0.1", json.dumps([got, self.tool("podcasts_list")]), "a feed's address may be private")
        self.assertEqual(len(self.tool("podcasts_episodes")["items"]), 2)
        self.assertIn("Already", self.tool("podcasts_subscribe", ok=False, podcast=got["podcast"]))
        undo()
        self.assertEqual(self.pod("list"), [])

    def test_unsubscribe_and_back(self):
        self.pod("subscribe", self.bread)
        got, undo = self.tool("podcasts_unsubscribe", podcast=self.pod("list")[0]["id"])
        self.assertEqual(self.pod("list"), [])
        del self.pod.env["NIGHTDRIVE_PODCASTS_TEST_LOCAL"]      # one of the user's own network comes back as it was kept
        undo()
        self.assertEqual([p["feed"] for p in self.pod("list")], [self.bread])
        self.assertIn("No subscription", self.tool("podcasts_unsubscribe", ok=False, podcast="0123456789abcdef"))

    def test_queue(self):
        eps = [e["id"] for e in self.tool("podcasts_episodes", podcast="1234567")["items"]]
        for e in eps[:2]:
            got, _ = self.tool("podcasts_queue", episode=e, where="end")
        self.assertEqual((got["place"], got["said"]), (2, "Added Episode b2 to Up Next"))
        _, undo = self.tool("podcasts_queue", episode=eps[1], where="next")
        self.assertEqual(self.pod.titles("queue"), ["Episode b2", "Episode b3"])
        undo()
        _, undo = self.tool("podcasts_queue", episode=eps[0], where="out")
        self.assertEqual(self.pod.titles("queue"), ["Episode b2"])
        undo()
        self.assertEqual(self.pod.titles("queue"), ["Episode b3", "Episode b2"])
        _, undo = self.tool("podcasts_queue", episode=eps[2], where="next")
        undo()
        self.assertEqual(self.pod.titles("queue"), ["Episode b3", "Episode b2"])
        self.assertIn("isn't in Up Next", self.tool("podcasts_queue", ok=False, episode=eps[2], where="out"))

    def test_only_what_the_directory_or_the_library_knows(self):
        """No address of Claude's own making is fetched (what it read could go out in one), and none on this network."""
        for t in ("podcasts_episodes", "podcasts_subscribe"):
            self.assertNotRegex("https://evil.example/?note=secret", self.tools[t]["inputSchema"]["properties"]["podcast"]["pattern"])
        self.assertIn("No podcast", self.tool("podcasts_subscribe", ok=False, podcast=self.bread))
        del self.pod.env["NIGHTDRIVE_PODCASTS_TEST_LOCAL"]
        self.feeds.asked.clear()
        self.tool("podcasts_subscribe", ok=False, podcast="1234567")
        self.assertFalse(any(a.startswith("/bread.xml") for a in self.feeds.asked))

    def test_an_error_tells_no_address(self):
        """A private feed's address may have its key in the path, which an error would tell."""
        self.pod("show", self.bread)
        f = next(Path(self.home).rglob("feeds.json"))
        pid = "0123456789abcdef"
        f.write_text(json.dumps({pid: {"t": 1, "feed": "http://127.0.0.1:9/private/SECRET/feed.xml", "local": True}}))
        for t in ("podcasts_episodes", "podcasts_subscribe"):
            said = self.tool(t, ok=False, podcast=pid)
            self.assertIn("Its feed: ", said)
            self.assertNotIn("SECRET", said)

    def test_play_undone(self):
        """play-episode's undo, the files' part: what played is what plays again, and Up Next is as it was."""
        self.pod("subscribe", self.bread)
        a, b, c = [e["id"] for e in self.pod("new", "--days", "99")]
        self.pod("now", a)
        self.pod("place", a, 60)
        for e in (b, c):
            self.pod("queue", "add", e)
        self.pod("played", c)
        self.pod("queue", "add", c)
        info = json.loads(self.claude("episode", c))
        self.assertEqual((info["place"], info["heard"], info["feed"]), (2, "yes", ""))
        self.pod("now", c)
        self.assertEqual([e["id"] for e in self.pod("queue")], [a, b])
        self.claude("unplay", a, c, "2", "yes")
        self.assertEqual([e["id"] for e in self.pod("queue")], [b, c])
        self.assertEqual((self.pod("now")["id"], self.pod("now")["place"]), (a, 60))
        self.assertTrue(self.pod("place", c)["played"])
        # Something else since: nothing to take back
        self.assertIn("Something else", self.claude("unplay", b, c, "0", "no", ok=False))

    def claude(self, *args, ok=True):
        import subprocess
        r = subprocess.run([sys.executable, str(LIB / "claude.py"), *args], env=self.pod.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        return r.stdout if ok else r.stderr

    def test_what_is_remembered_outlives_the_news(self):
        """What was done to an episode of a podcast not subscribed to is remembered after news.py has written its own."""
        far = self.feeds.put("far", item("f1", 1))
        ep = self.pod("show", far)["items"][0]["id"]
        self.pod("queue", "add", ep, "--feed", far)
        self.pod("announce")
        self.pod("queue", "remove", ep)
        for f in Path(self.home, ".cache/nightdrive/podcasts/looks").iterdir():
            f.unlink()
        self.feeds.pages.clear()
        self.pod("queue", "add", ep)
        self.assertEqual(self.pod.titles("queue"), ["Episode f1"])


if __name__ == "__main__":
    unittest.main()
