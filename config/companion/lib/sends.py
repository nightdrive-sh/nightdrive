"""Messages sent into sessions, each once (#6090): the page gives a message an id and keeps it for Send again after an
answer that never came (the connection went), so one that got there isn't typed a second time. How each went is logged,
never its words.
"""
import collections
import re
import subprocess
import threading

import control
import pictures
import taskruns

KEPT = 100          # ids remembered; the page asks again within minutes
ID = re.compile(r"[A-Za-z0-9-]{8,64}")


class Sends:
    def __init__(self):
        self.lock = threading.Lock()
        self.known = collections.OrderedDict()      # id → {"lock", "how": None until it went}

    def message(self, ses, sid, body):
        """The page's message ({id, text, submit}) into session sid of ses (sessions.Sessions), once"""
        text, submit, run = body.get("text", ""), bool(body.get("submit")), ses.run(sid)

        def say(again):
            if not run:
                if submit and (ses.permission(sid) or ses.question(sid) or sid in ses.asking):
                    raise ValueError("It asks you something: answer that first. Nothing was sent")
                return control.type_text(sid, text, submit, ses.pids.get(sid), again)
            # a Tasks run has no window to type in: the words are its next turn, or the running one's next step (#4308)
            if again:
                raise again
            try:
                # its pictures' lines stay lines (pictures.py, #4793)
                return taskruns.say(run, pictures.with_marks(str(text), control.clean))
            except subprocess.TimeoutExpired:       # its text has the whole command, the message in it
                raise control.Unsure("Tasks didn't answer in time: it may have gone already", final=True) from None
        return self.once(body.get("id"), sid, say, ours=not run)

    def once(self, key, where, send, ours=True):
        """send(again)'s word for how it went ("taken", "typed"), or that of the time it already went. A failed one may be
        tried again: its ValueError goes to the page, and again is the Unsure it left, None when nothing had been typed.
        An older page gives no id: each of its requests is a message. ours: its errors are our own words, which never
        quote the message (else only their kind is logged)."""
        entry = {"lock": threading.Lock(), "how": None, "again": None}
        if isinstance(key, str) and ID.fullmatch(key):
            with self.lock:
                entry = self.known.setdefault(key, entry)
                while len(self.known) > KEPT:
                    self.known.popitem(last=False)
        with entry["lock"]:             # a second request while the first is typing waits for it
            if entry["how"]:
                log(where, "asked again, not typed again")
                return entry["how"]
            try:
                entry["how"] = send(entry["again"]) or "typed"
            except Exception as e:
                if isinstance(e, control.Unsure):
                    entry["again"] = e
                said = isinstance(e, ValueError) and (ours or isinstance(e, control.Unsure))
                log(where, f"not sent: {e if said else type(e).__name__}")
                raise
            log(where, entry["how"])
            return entry["how"]


def log(where, how):
    print(f"companion: message to {where}: {how}", flush=True)
