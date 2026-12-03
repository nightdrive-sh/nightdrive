"""The demo's Ask Claude (ask.py, `companion --demo`): a conversation of its own in a throwaway folder, written as
ask-claude writes one, and a request answered by itself a moment later with a step and a few words. Nothing runs
Claude, and the computer's own conversations aren't read."""
import json
import os
import tempfile
import threading
import time
import uuid

import ask

ANSWER_AFTER = 2.5      # seconds a demo request "works" before it answers
FIRST = [
    {"type": "nightdrive_turn", "prompt": "What's on my calendar today?", "at": 0},
    {"type": "stream_event", "event": {"type": "content_block_start",
                                       "content_block": {"type": "tool_use", "id": "t1", "name": "mcp__nightdrive__calendar_events"}}},
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "input": {"query": "today"}}]}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": False}]}},
    {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text":
        "Two things today:\n\n- **10:00** Design review (Meet)\n- **14:30** Dentist, Kamppi"}}},
    {"type": "stream_event", "event": {"type": "content_block_stop"}},
    {"type": "nightdrive_end", "status": "done", "message": "", "at": 0},
]


class Demo(ask.Ask):
    def __init__(self):
        super().__init__(script=None, state_dir=tempfile.mkdtemp(prefix="companion-ask-"))
        self.cid = str(uuid.uuid4())
        self._write(FIRST, fresh=True)

    def _write(self, events, fresh=False):
        os.makedirs(self.conv_dir(self.cid), exist_ok=True)
        with open(os.path.join(self.dir, "current"), "w") as f:
            f.write(self.cid + "\n")
        now = int(time.time() * 1000)
        with open(self._events(self.cid), "w" if fresh else "a") as f:
            for ev in events:
                if "at" in ev:
                    ev = dict(ev, at=now)
                f.write(json.dumps(ev) + "\n")

    def _run(self, args):
        if args[0] == "--cancel":
            if self.state().get("running"):
                self._write([{"type": "nightdrive_end", "status": "cancelled", "message": "", "at": 0}])
            return 0, ""
        if args[0] != "--start":
            return 0, "{}"
        if self.state().get("running"):
            return 4, '{"error": "busy"}'
        text = args[-1]
        if "--name" in args:
            self.cid = str(uuid.uuid4())
        self._write([{"type": "nightdrive_turn", "prompt": text, "at": 0, **({"dictated": True} if "--dictated" in args else {})},
                     FIRST[1], FIRST[2]], fresh="--name" in args)
        threading.Timer(ANSWER_AFTER, self._answer, [self.cid, text]).start()
        return 0, json.dumps({"id": self.cid})

    def _answer(self, cid, text):
        if cid != self.cid or not self.state().get("running"):
            return
        # A request that names someone the demo doesn't know gets Claude's question back, marked unsure (#3122)
        answer = ("[?] Which Ville: Ville Mäkinen or Ville Korhonen?" if "ville" in text.lower()
                  else f"This is the demo: on the computer Claude would answer “{text[:60]}”.")
        self._write([FIRST[3], {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {
            "type": "text_delta", "text": answer}}}, FIRST[5], FIRST[6]])
