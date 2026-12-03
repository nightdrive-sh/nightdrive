#!/usr/bin/env python3
"""A message written while a turn runs, given to Claude at once (#4308; Jari 3.12.: as in a terminal, not kept for
the turn's end). turn.py takes it from SID.queue within a moment and writes it on Claude's stdin; Claude Code reads it
in at its next tool step, in the same turn. Until then it is SID.sent, which the thread shows as sent (pending.py).
What Claude never read in (a Stop, a crash) goes back to the queue's head (requeue).

Kept to the standard library, as turn.py.
"""

import fcntl
import json
import os
from pathlib import Path


def requeue(path, texts):
    """Given to a Claude that ended before it read them in (a Stop, a crash): back at the head of the queue, in their
    order, so the next turn (or take_left) has them. Locked as runs.say writes and take_queue takes it"""
    if not texts:
        return
    while True:
        with open(path, "a+", encoding="utf-8") as q:
            fcntl.flock(q, fcntl.LOCK_EX)
            try:
                same = os.stat(path).st_ino == os.fstat(q.fileno()).st_ino
            except OSError:
                same = False
            if not same:                  # taken (renamed away) meanwhile: into the new queue
                continue
            q.seek(0)
            rest = q.read()
            q.seek(0)
            q.truncate()
            q.write("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in texts) + rest)
            return


def said_text(e):
    """A user message's words from Claude's stream (its replay): text, or a list of parts"""
    c = (e.get("message") or {}).get("content")
    if isinstance(c, list):
        c = "\n".join(str(x.get("text") or "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return c if isinstance(c, str) else None


class Sent:
    """What was given to Claude while its turn ran (#4308) and it hasn't read in yet: SID.sent, one JSON string a line,
    which the thread shows as sent (pending.py) until the transcript has it. Claude Code reads such a message in with
    its next tool result (a queued_command in the transcript, where it was read) and replays it on stdout; one written
    after its last step it takes as a turn of its own right after the result, in the same process. Its replay marks it
    taken; it leaves the file at the next event, by when the transcript has it (as pending.taken waits for one)"""

    def __init__(self, path):
        self.path = path
        self.texts = []
        self.took = 0                 # of texts, the first ones replayed: gone at the next event
        path.unlink(missing_ok=True)

    def add(self, text):
        self.texts.append(text)
        self._write()

    def seen(self, e):
        """Each event from Claude: a replay of one of ours marks it, any other lets the marked ones go"""
        if e.get("type") == "user" and e.get("isReplay"):
            text = said_text(e)
            if text is not None and text in self.texts[self.took:]:
                at = self.texts.index(text, self.took)
                self.texts.insert(self.took, self.texts.pop(at))
                self.took += 1
            return
        if self.took:
            del self.texts[:self.took]
            self.took = 0
            self._write()

    def left(self):
        """What it hasn't read in, the file emptied"""
        out = self.texts[self.took:]
        self.texts, self.took = [], 0
        self._write()
        return out

    def _write(self):
        if self.texts:
            tmp = self.path.with_suffix(".sent.tmp")
            tmp.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in self.texts), encoding="utf-8")
            os.replace(tmp, self.path)
        else:
            self.path.unlink(missing_ok=True)


def texts(path):
    """SID.sent's messages, oldest first; [] when none"""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            t = json.loads(line)
        except ValueError:
            continue
        if isinstance(t, str) and t.strip():
            out.append(t.strip())
    return out
