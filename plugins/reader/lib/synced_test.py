#!/usr/bin/env python3
"""What Reader remembers for the Hub's sync (#6375): merge.py's rule, the marks' and the feeds' change times (marks.py,
feedlog.py), and a story from another device made whole here (synced.py, fetch.own_picture). Two devices through a Hub:
config/hub/lib/reader_sync_test.py. On a throwaway home, with a server on 127.0.0.1 only."""

import contextlib
import http.server
import io
import itertools
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HOME = tempfile.mkdtemp(prefix="reader-synced-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedlog  # noqa: E402
import fetch  # noqa: E402
import images  # noqa: E402
import marks  # noqa: E402
import merge  # noqa: E402
import reader  # noqa: E402
import store  # noqa: E402
import synced  # noqa: E402

A, B, C = ("https://%s.invalid/feed" % x for x in "abc")
ONE, TWO = "11" * 8, "22" * 8
DAY = 86400


def quiet(*argv):
    with contextlib.redirect_stdout(io.StringIO()):
        reader.main(list(argv))


def feed(url, title="", titled=1, on=True, at=1):
    return {store.feed_id(url): {"url": url, "title": title, "titled": titled, "on": on, "at": at}}


def feeds(at, *each):
    d = {k: v for f in each for k, v in f.items()}
    return {"v": 1, "feeds": d, "order": {"at": at, "ids": list(d)}}


class MergeTest(unittest.TestCase):
    def test_the_same_result_in_any_order_and_again(self):
        docs = {merge.FEEDS: [feeds(1, feed(A), feed(B)), feeds(1, feed(C), feed(A, "Name", 5)),
                              feeds(9, feed(B, on=False, at=7), feed(A, "Other", 5))],
                "marks/11.json": [{"v": 1, "marks": {ONE: m}} for m in (
                    {"read": [5, 5000]}, {"read": [0, 5000], "later": [3, 3000]}, {"later": [0, 9000], "saved": [2, 2000]})],
                merge.OPENS: [{"v": 1, "opens": {d * 12: {store.feed_id(A): n}}} for d, n in (("a", 2), ("a", 5), ("b", 1))]}
        for path, three in docs.items():
            got = []
            for x, y, z in itertools.permutations(three):
                d = merge.join(path, merge.join(path, x, y), z)
                self.assertEqual(merge.parse(path, merge.dump(d)), d)
                self.assertEqual(merge.join(path, d, y), d)
                got.append(d)
            for d in got[1:]:
                self.assertEqual({**d, "order": 0}, {**got[0], "order": 0})
        self.assertEqual(marks_of(docs), {"read": [5, 5000], "later": [0, 9000], "saved": [2, 2000]})

    def test_a_removal_and_a_name_go_apart(self):
        fid = store.feed_id(A)
        d = merge.join(merge.FEEDS, feeds(1, feed(A, "New", titled=9)), feeds(1, feed(A, "Old", on=False, at=5)))
        self.assertEqual((d["feeds"][fid]["on"], d["feeds"][fid]["title"]), (False, "New"))

    def test_order_the_later_with_what_the_other_added(self):
        self.assertEqual(merge.join_order({"at": 9, "ids": ["c", "a"]}, {"at": 1, "ids": ["a", "b", "c", "d"]}),
                         {"at": 9, "ids": ["c", "d", "a", "b"]})

    def test_what_isnt_a_file_of_it(self):
        good = {"v": 1, "marks": {ONE: {"read": [1, 1]}}}
        self.assertTrue(merge.parse("marks/11.json", merge.dump(good)))
        for path, d in (("marks/22.json", good), ("marks/11.json", {"marks": {ONE: {"read": [1]}}}), ("marks/11.json", []),
                        ("marks/11.json", {"marks": {"../../x": {"read": [1, 1]}}}), ("other.json", {}),
                        (merge.FEEDS, {"feeds": {"0" * 10: feed(A)[store.feed_id(A)]}, "order": {"at": 1, "ids": []}}),
                        (merge.text_path(ONE), {"source": "page", "blocks": [{"t": "p", "h": {}}]})):
            self.assertIsNone(merge.parse(path, json.dumps(d).encode()), (path, d))
        self.assertIsNone(merge.parse(merge.FEEDS, b"[" * 100000))


def marks_of(docs):
    return merge.join("marks/11.json", merge.join("marks/11.json", *docs["marks/11.json"][:2]), docs["marks/11.json"][2])["marks"][ONE]


class Home(unittest.TestCase):
    def setUp(self):
        for d in (store.CONFIG_DIR, store.DATA_DIR, store.CACHE_DIR, synced.root()):
            for f in sorted(Path(d).rglob("*"), reverse=True):      # this test's own home
                f.unlink() if f.is_file() else f.rmdir()

    def state(self):
        return store.load(store.STATE, {})

    def urls(self):
        return [f["url"] for f in store.feeds()]


class RememberTest(Home):
    def test_an_older_state_counts_as_changed_when_marked(self):
        state = {"read": {ONE: 100}}
        self.assertEqual(marks.get(state, ONE), {"read": [100, 100000]})
        self.assertFalse(marks.take(state, ONE, {"read": [0, 99999]}))
        self.assertTrue(marks.take(state, ONE, {"read": [0, 100001]}))
        self.assertEqual((state["read"], marks.get(state, ONE)), ({}, {"read": [0, 100001]}))

    def test_a_put_back_story_keeps_its_place(self):
        state = {"later": {ONE: 100}}
        marks.put(state, "later", ONE, False, now=500)
        marks.put(state, "later", ONE, True, now=501, since=100)
        self.assertEqual(marks.get(state, ONE), {"later": [100, 501000]})

    def test_a_read_mark_outlives_its_story_but_not_for_good(self):
        now = time.time()
        state = {"read": {ONE: int(now - 50 * DAY), TWO: int(now - 70 * DAY)}, "saved": {}}
        store.prune({}, state)
        self.assertEqual(list(state["read"]), [ONE])
        marks.put(state, "read", ONE, False, now=now - 50 * DAY)
        marks.tidy(state, {}, now)
        self.assertIn(ONE, state["at"]["read"])
        marks.tidy(state, {}, now + 20 * DAY)
        self.assertEqual((state["read"], state["at"]["read"]), ({}, {}))
        kept = {"read": {TWO: 5}, "saved": {TWO: 5}}        # in Saved: with its read mark, however old
        marks.tidy(kept, {}, now)
        self.assertEqual((kept["read"], kept["saved"]), ({TWO: 5}, {TWO: 5}))

    def test_an_old_mark_doesnt_go_back_and_forth(self):
        """Dropped from the folder by a device whose clock is ahead, it isn't added again by this one, nor dropped alone."""
        now = time.time()
        store.save(store.STATE, {"read": {ONE: int(now - 59 * DAY)}})
        synced.exchange()
        self.assertFalse(os.path.exists(os.path.join(synced.root(), "marks/11.json")))
        synced._write("marks/11.json", merge.dump({"v": 1, "marks": {ONE: {"read": [5, 5000]}}}))
        self.assertFalse(synced.waiting())

    def test_feeds_lost_and_one_added(self):
        store.save_feeds([{"url": A}, {"url": B}])
        synced.exchange()
        os.unlink(store.FEEDS)
        with feedlog.changing() as rows:
            rows.append({"url": C, "title": ""})
        self.assertEqual(self.urls(), [A, B, C])
        Path(store.FEEDS).write_text("")                # cut off by a full disk: lost too
        synced.exchange()
        self.assertEqual(self.urls(), [A, B, C])

    def test_a_broken_feeds_file_is_kept_beside(self):
        store.save_feeds([{"url": A}])
        synced.exchange()
        Path(store.FEEDS).write_text("{mine")
        with feedlog.changing() as rows:
            rows.append({"url": B, "title": ""})
        self.assertEqual(self.urls(), [A, B])
        self.assertEqual(Path(store.FEEDS + ".broken").read_text(), "{mine")
        Path(store.FEEDS).write_text("{again")
        with self.assertRaises(SystemExit):
            quiet("rename", C, "No such feed")          # nothing changed, so the edit stays where it is
        self.assertEqual(Path(store.FEEDS).read_text(), "{again")
        quiet("rename", A, "Name")
        self.assertEqual([Path(store.FEEDS + x).read_text() for x in (".broken", ".broken.2")], ["{mine", "{again"])

    def test_the_last_feed_removed_stays_so(self):
        store.save_feeds([{"url": A}])
        synced.exchange()
        quiet("remove", A)
        synced.exchange()
        self.assertEqual(self.urls(), [])

    def test_a_folder_made_anew_is_told_until_a_sync_went_through(self):
        store.save_feeds([{"url": A}])
        synced.exchange()
        self.assertEqual(synced.anew(), [merge.FEEDS])
        synced.exchange()
        self.assertEqual(synced.anew(), [merge.FEEDS])
        synced.sent()
        self.assertEqual(synced.anew(), [])

    def test_marks_lost_dont_delete_the_stories(self):
        store.save(store.ITEMS, {ONE: {"id": ONE, "feed": store.feed_id(A), "title": "T", "published": 1}})
        quiet("save", ONE)
        synced.exchange()
        os.unlink(store.STATE)
        os.unlink(os.path.join(synced.root(), "marks/11.json"))
        synced.exchange()
        self.assertEqual((synced.listed("stories"), synced.ended(ONE)), ({ONE}, False))


def png():
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 400, 300) + b"\x08\x02\0\0\0" + b"\0" * 4


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(png())

    def log_message(self, *a):
        pass


class StoryTest(Home):
    def test_a_story_from_the_hub_gets_its_pictures_here(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d/" % server.server_address[1]
        story = synced.pack_story({"id": ONE, "feed": store.feed_id(A), "title": "T", "link": base, "published": 5,
                                   "image": {"path": "/x", "url": base + "hero.png"}})
        text = synced.pack_text({"source": "page", "blocks": [{"t": "p", "h": "Words <i>here</i><img src='file:///x'>"},
                                                              {"t": "img", "src": base + "in.png", "path": "/x", "iw": 1}]})
        os.makedirs(synced.root(), exist_ok=True)
        for path, d in ((merge.story_path(ONE), story), (merge.text_path(ONE), text),
                        ("marks/11.json", {"v": 1, "marks": {ONE: {"saved": [7, 7000]}}})):
            synced._write(path, merge.dump(d))
        self.assertEqual(synced.exchange(), {"changed": True, "fetch": True})
        self.assertEqual(synced.exchange(), {"changed": False, "fetch": False})
        real = images.fetch         # the test's server, on this machine, stands for the web
        with mock.patch.object(images, "fetch", lambda url, **more: real(url, **{**more, "local": True})):
            quiet("article", ONE)
        it = store.load(store.ITEMS, {})[ONE]
        self.assertNotIn("picture", it)
        self.assertTrue(os.path.exists(it["image"]["path"]))
        blocks = store.load(store.content_path(ONE), {})["blocks"]
        self.assertEqual(blocks[0]["h"], "Words <i>here</i>")
        self.assertTrue(os.path.exists(blocks[1]["path"]))
        self.assertFalse(synced.waiting())

    def test_not_from_the_local_network(self):
        it = {"id": ONE, "link": "", "picture": "http://127.0.0.1:9/x.png", "image": None}
        store.save(store.ITEMS, {ONE: it})
        fetch.own_picture(it)
        self.assertIsNone(it["image"])
        d = {**synced.pack_story({"id": ONE}), "link": "file:///etc/passwd", "picture": "file:///x"}
        self.assertEqual({k: v for k, v in synced.unpack_story(d, 1).items() if k in ("link", "picture", "local")},
                         {"link": "", "local": False})


if __name__ == "__main__":
    unittest.main()
