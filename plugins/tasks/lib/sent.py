#!/usr/bin/env python3
"""A message written while a turn runs, given to Claude at once (#4308; Jari 3.12.: as in a terminal, not kept for
the turn's end). turn.py takes it from SID.queue within a moment and writes it on Claude's stdin; Claude Code reads it
in at its next tool step, in the same turn. Until then it is SID.sent, which the thread shows as sent (pending.py).
What Claude never read in (a Stop, a crash) goes back to the queue's head (message_queue.requeue), and what a killed
turn.py left here does too, at the session's next turn (recover).

Kept to the standard library, as turn.py.
"""

from message_queue import requeue, rows, write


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
    taken ({"read": text} in the file, so recover() doesn't give it twice); it leaves the file at the next event, by
    when the transcript has it (as pending.taken waits for one)"""

    def __init__(self, path):
        self.path = path
        self.texts = []
        self.took = 0                 # of texts, the first ones replayed: gone at the next event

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
                self._write()
            return
        if self.took:
            del self.texts[:self.took]
            self.took = 0
            self._write()

    def unread(self):
        """What it hasn't read in. The file keeps them until they are somewhere else (clear), so a turn.py killed in
        between loses none"""
        return self.texts[self.took:]

    def clear(self):
        self.texts, self.took = [], 0
        self._write()

    def _write(self):
        write(self.path, [{"read": t} for t in self.texts[:self.took]] + self.texts[self.took:])


def texts(path):
    """SID.sent's messages, oldest first, for the thread; [] when none"""
    out = [r.get("read") if isinstance(r, dict) else r for r in rows(path)]
    return [t.strip() for t in out if isinstance(t, str) and t.strip()]


def recover(path, queue_path, give=requeue):
    """A SID.sent with no turn running: its turn.py was killed (out of memory, a power cut) before Claude had read
    these in. They wait in the queue again, first (give: turn.give_back, on another computer)"""
    left = [t for t in rows(path) if isinstance(t, str) and t.strip()]
    give(queue_path, left)
    path.unlink(missing_ok=True)
