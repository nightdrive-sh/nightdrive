"""Ask Claude from the page (ask.py, #4397): the latest conversation's state, its events slimmed for the page, a
request going on with it or starting anew, and a card's file only as a card names it. ask-claude is a stand-in script
that writes down its arguments; the conversations are in a throwaway folder.

    .github/ci/check.py --test config/companion/lib/ask_test.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ask  # noqa: E402

CID = "0f8fbd8e-0000-4000-8000-000000000001"
TURN = {"type": "nightdrive_turn", "prompt": "Play some jazz", "at": 1}
END = {"type": "nightdrive_end", "status": "done", "message": "", "at": 2}
SECRET = "Dear Mikko, the code is 4711"


def delta(text):
    return {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.log = os.path.join(self.dir, "args")
        self.script = os.path.join(self.dir, "ask-claude")
        with open(self.script, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$@" >> {self.log}\necho "${{OUT:-{{\\"id\\": \\"{CID}\\"}}}}"\n'
                    'exit "${CODE:-0}"\n')
        os.chmod(self.script, 0o755)
        self.ask = ask.Ask(script=self.script, state_dir=self.dir)

    def conversation(self, events, cid=CID, age=0):
        os.makedirs(os.path.join(self.dir, cid), exist_ok=True)
        with open(os.path.join(self.dir, "current"), "w") as f:
            f.write(cid + "\n")
        path = os.path.join(self.dir, cid, "events.jsonl")
        with open(path, "w") as f:
            f.writelines(json.dumps(e) + "\n" for e in events)
        if age:
            os.utime(path, (time.time() - age, time.time() - age))

    def args(self):
        try:
            with open(self.log) as f:
                return f.read().split("\n")[:-1]
        except FileNotFoundError:
            return []


class State(Base):
    def test_none_yet(self):
        self.assertEqual(self.ask.state(), {})

    def test_running_then_ended(self):
        self.conversation([TURN])
        got = self.ask.state()
        self.assertEqual((got["id"], got["running"], got["prompt"]), (CID, True, "Play some jazz"))
        with open(os.path.join(self.dir, CID, "events.jsonl"), "a") as f:
            f.write(json.dumps(END) + "\n")
        got = self.ask.state()
        self.assertEqual((got["running"], got["status"], got["ended"], got["turn"]), (False, "done", 2, 1))
        self.assertEqual(got["size"], os.path.getsize(os.path.join(self.dir, CID, "events.jsonl")))

    def test_a_half_written_line_waits(self):
        self.conversation([TURN])
        with open(os.path.join(self.dir, CID, "events.jsonl"), "a") as f:
            f.write('{"type": "nightdrive_end", "sta')
        got = self.ask.state()
        self.assertTrue(got["running"])
        self.assertEqual(self.ask.read(CID, got["size"])["lines"], [])

    def test_a_stuck_turn_is_asked_about(self):
        self.conversation([TURN], age=ask.STUCK_AFTER + 10)
        self.ask.state()
        self.ask.fixing.join(5)
        self.assertEqual(self.args(), ["--current"])

    def test_asking_holds_nothing_up(self):
        # the server's whole look waited on it, and its AskError failed the look (#4779)
        self.conversation([TURN], age=ask.STUCK_AFTER + 10)
        with open(self.script, "w") as f:
            f.write("#!/bin/sh\nsleep 3\n")
        start = time.time()
        self.assertTrue(self.ask.state()["running"])
        self.assertLess(time.time() - start, 1)
        os.remove(self.script)      # ask-claude gone: an AskError, on the thread, not here
        self.ask.asked = 0
        with mock.patch("builtins.print"):
            self.assertTrue(self.ask.state()["running"])
            self.ask.fixing.join(5)


class Read(Base):
    def test_slimmed(self):
        self.conversation([TURN,
            {"type": "system", "subtype": "init", "tools": ["x"] * 50},
            {"type": "stream_event", "event": {"type": "content_block_start",
                                               "content_block": {"type": "tool_use", "id": "t1", "name": "mcp__nightdrive__mail_search", "input": {}}}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Looking"},
                {"type": "tool_use", "id": "t1", "input": {"query": "Mikko", "limit": 5, "deep": {"a": 1}}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": False,
                                                      "content": SECRET}]}},
            delta("Found "), delta("one "), delta("mail."),
            {"type": "stream_event", "event": {"type": "content_block_stop", "index": 0}},
            {"type": "result", "result": SECRET}, END])
        got = self.ask.read(CID, 0)
        text = json.dumps(got)
        self.assertNotIn(SECRET, text)          # what a tool read never reaches the page
        kinds = [ln["type"] for ln in got["lines"]]
        self.assertEqual(kinds, ["nightdrive_turn", "stream_event", "assistant", "user", "stream_event", "stream_event",
                                 "nightdrive_end"])
        self.assertEqual(got["lines"][2]["message"]["content"], [{"type": "tool_use", "id": "t1", "input": {"query": "Mikko"}}])
        self.assertEqual(got["lines"][4]["event"]["delta"]["text"], "Found one mail.")
        self.assertFalse(got["more"])
        self.assertEqual(self.ask.read(CID, got["next"])["lines"], [])

    def test_a_long_argument_is_cut(self):
        self.conversation([{"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "t", "input": {"text": "x" * 5000, "to": ["a@b"] * 9}}]}}])
        got = self.ask.read(CID, 0)["lines"][0]["message"]["content"][0]["input"]
        self.assertEqual((len(got["text"]), len(got["to"])), (ask.INPUT_MAX, 5))

    def test_a_line_longer_than_a_read_is_passed_over(self):
        old = ask.READ_MAX
        ask.READ_MAX = 100
        self.addCleanup(setattr, ask, "READ_MAX", old)
        self.conversation([TURN, {"type": "user", "message": {"content": [{"type": "tool_result", "content": "y" * 300}]}}, END])
        lines, start = [], 0
        for _ in range(20):
            got = self.ask.read(CID, start)
            lines += got["lines"]
            start = got["next"]
            if not got["more"]:
                break
        self.assertEqual([ln["type"] for ln in lines], ["nightdrive_turn", "nightdrive_end"])

    def test_bad_ids(self):
        for cid in ("", "../etc", "x" * 36):
            with self.assertRaises(ask.AskError):
                self.ask.read(cid, 0)
        self.assertEqual(self.ask.get([], {"id": [CID], "from": ["x"]})[0], 400)


class Start(Base):
    def test_goes_on_with_the_latest(self):
        self.conversation([TURN, END])
        self.assertEqual(self.ask.post([], {"text": " Louder ", "dictated": True}), (200, {"id": CID}))
        self.assertEqual(self.args(), ["--start", "--dictated", "--resume", CID, "--", "Louder"])

    def test_new_when_asked_or_idle(self):
        self.conversation([TURN, END])
        self.ask.post([], {"text": "First line that is rather long, longer than forty\nsecond", "fresh": True})
        self.assertEqual(self.args()[:3], ["--start", "--name", "First line that is rather long, longer…"])
        os.remove(self.log)
        self.conversation([TURN, END], age=ask.FRESH_AFTER + 5)
        self.ask.post([], {"text": "Hi"})
        self.assertEqual(self.args(), ["--start", "--name", "Hi", "--", "Hi"])

    def test_answers(self):
        self.assertEqual(self.ask.post([], {"text": "  "})[0], 400)
        self.assertEqual(self.ask.post([], {"text": "x" * (ask.TEXT_MAX + 1)})[0], 413)
        os.environ.update(CODE="4", OUT='{"error": "busy"}')
        self.addCleanup(lambda: [os.environ.pop(k, None) for k in ("CODE", "OUT")])
        self.assertEqual(self.ask.post([], {"text": "Hi"})[0], 409)
        os.environ.update(CODE="3", OUT='{"error": "notools"}')
        self.assertEqual(self.ask.post([], {"text": "Hi"})[0], 503)

    def test_pictures_go_attached_and_are_removed_after(self):
        # The page's pictures (#4793): only Companion's own go, each as --attach, and its copy goes once the
        # conversation has one; another file of the user's is refused, and nothing starts
        import pictures
        folder = os.path.join(self.dir, "pictures")
        self.ask.pictures = pictures.Pictures(None, folder, tasks="")
        a = self.ask.pictures.keep({"to": "ask", "name": "a.png", "data": "iVBORw0KGgo="})["path"]
        b = self.ask.pictures.keep({"to": "ask", "name": "a.png", "data": "iVBORw0KGgo="})["path"]
        self.assertEqual(self.ask.post([], {"text": "What is this?", "attach": [a, b]}), (200, {"id": CID}))
        self.assertEqual(self.args(), ["--start", "--attach", a, "--attach", b, "--name", "What is this?", "--",
                                       "What is this?"])
        self.assertFalse(os.path.exists(a) or os.path.exists(b))
        os.remove(self.log)
        mine = os.path.join(self.dir, "secret.png")
        open(mine, "wb").close()
        for attach in ([mine], [a], "x", [folder + "/../secret.png"], [a] * (ask.ATTACH_MOST + 1)):
            self.assertEqual(self.ask.post([], {"text": "Hi", "attach": attach})[0], 400, attach)
        self.assertEqual(self.args(), [])

    def test_cancel(self):
        self.assertEqual(self.ask.post(["cancel"], None), (200, {"ok": True}))
        self.assertEqual(self.args(), ["--cancel"])
        self.assertEqual(self.ask.post(["nope"], {})[0], 404)


class Files(Base):
    def test_only_a_cards_file(self):
        self.conversation([TURN, END])
        os.makedirs(os.path.join(self.dir, CID, "files"))
        for name in ("engine.ogg", "other.bin"):
            with open(os.path.join(self.dir, CID, "files", name), "wb") as f:
                f.write(b"OggS")
        with open(os.path.join(self.dir, CID, "results.json"), "w") as f:
            json.dump({"version": 1, "cards": [{"type": "sound", "file": "engine.ogg", "mime": "audio/ogg"}, "junk"]}, f)
        self.assertEqual(len(self.ask.get(["results"], {"id": [CID]})[1]["cards"]), 1)
        code, (path, mime) = self.ask.get(["files", "engine.ogg"], {"id": [CID]})
        self.assertEqual((code, os.path.basename(path), mime), (200, "engine.ogg", "audio/ogg"))
        for name in ("other.bin", "..", "../current"):
            self.assertEqual(self.ask.get(["files", name], {"id": [CID]})[0], 404)


if __name__ == "__main__":
    unittest.main()
