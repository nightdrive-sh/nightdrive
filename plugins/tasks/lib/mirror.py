#!/usr/bin/env python3
"""A run on another computer kept here (#4203, remote.py): `mirror.py SID`, in a transient systemd user unit of its
own (nightdrive-mirror-…), started by remote.launch. Over one ssh connection to remote_agent's serve it keeps the
session's files in Tasks' runs folder as they are on the host:
- in:  SID.jsonl (the turns' events) and Claude Code's transcript (SID.transcript.jsonl, the thread), appended from
       where it is (SID.mirror.json keeps the places), the question Claude waits on (SID.ask.json), what the turn
       took from the queue (dropped from the queue here), and the state: SID.pid holds this mirror's pid while a
       turn runs there (its time the turn's start), SID.hold while Claude is kept for background commands
- out: SID.queue as it is here (the window's messages, an edit of a queued one) and SID.answer.json (Allow/Deny),
       the files they name copied there first, those the user gave (remote_files.py, #4309, #4702); a message
       given back is taken only when it went from here
- both: the session's calls to Nightdrive's tools (#4204, remote_tools.py there) come in and are made here, one at a
       time in a thread of their own (one may wait for the user's card), as the session (remote_calls.apply); each
       answer goes back. SID.calls.json keeps the answers of the last calls, so a call made before the link dropped
       isn't made again and its answer is sent once more

A dropped connection (sleep, another network) is made again, waiting longer each time up to a minute, and goes on
from the places kept, so nothing is lost or doubled; meanwhile the run shows as it last was. The mirror ends once the
run has ended there and nothing waits here, unless a new launch came (it acknowledges each in SID.mirror.json, so
remote.ensure_mirror knows whether to start another).
"""

import fcntl
import hashlib
import json
import os
import queue
import sys
import threading
import time
import traceback

import message_queue
import private
import remote
import remote_calls
import remote_files
import runs
import store

POLL = 0.3          # s
# s: the run over and nothing waiting this long, the mirror ends (a test waits less)
IDLE = float(os.environ.get("NIGHTDRIVE_MIRROR_IDLE") or 8)
# s: nothing from the host this long (it sends its state every 10), the link is dead. Bytes count, not only whole
# lines: a call's files (20 MB) come as one line, which a slow link takes longer than this over (#4706)
SILENT = float(os.environ.get("NIGHTDRIVE_MIRROR_SILENT") or 40)
# s: a host not heard from this long, and nothing here that shows its run, the mirror gives up (a launch or a revive
# starts another); one that shows a turn keeps trying, and Stop ends it here (remote.end_here)
GIVE_UP = float(os.environ.get("NIGHTDRIVE_MIRROR_GIVE_UP") or 3600)
READ = 1 << 16      # bytes read at once
BACKOFF = (1, 2, 5, 10, 20, 30, 60)     # s: before each new connection after a failed one
KEPT_RESULTS = 20   # the answers of the last calls, kept in SID.calls.json
RESEND = 900        # s: an answer this new is sent again on a new connection (remote_tools.WAIT: its call waits)


def log(text):
    print(f"mirror: {text}", file=sys.stderr, flush=True)


class Mirror:
    def __init__(self, sid):
        self.sid = sid
        self.f = runs.files(sid)
        self.r = remote.files(sid)
        self.host = remote.parse(remote.folder_of(sid))[0]
        kept = self.read_json(self.r["mirror"]) or {}
        self.at = {k: int(kept.get(k) or 0) for k in ("events", "transcript", "taken", "calls", "returned")}
        self.seen = int(kept.get("seen") or 0)
        # The host's files' inodes as last mirrored: serve's tail tells a file cut there by it (#4922)
        self.ids = {k: str(kept.get(k + "_id") or "") for k in ("events", "transcript")}
        self.pending = None         # a tail being appended, kept before it is (appended())
        self.appended(kept.get("pending"))
        self.launched = time.time()
        self.there = None           # the host's last state
        self.sent = None            # the queue last sent, with the taken count it was sent at
        self.answer_sent = None
        self.heard = False          # whether the last connection got a word from the host
        self.last_heard = time.time()
        self.saving = threading.Lock()
        # The tools' calls: the answers kept ([id, at, result]), the calls not yet made, the answers to send
        self.results = (self.read_json(self.r["calls"]) or {}).get("results") or []
        self.calls = queue.Queue()
        self.busy = set()           # ids of calls queued or being made
        self.outbox = queue.Queue()
        self.calls_in = self.at["calls"]
        threading.Thread(target=self.make_calls, daemon=True).start()
        self.save()

    # Files here

    @staticmethod
    def read_json(path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def save(self):
        with self.saving:
            ids = {k + "_id": v for k, v in self.ids.items()}
            more = {"pending": self.pending} if self.pending else {}
            store.write(self.r["mirror"], json.dumps(dict(self.at, **ids, **more, seen=self.seen, pid=os.getpid()))
                        + "\n")

    def tail_file(self, name):
        return self.f["events"] if name == "events" else self.r["transcript"]

    def appended(self, p):
        """A mirror killed between a tail's append and its place's save (#4709): the host sent the same lines again,
        and the thread had them twice. Its pending says where the file ended before and the tail's hash: found there
        whole, the place is the tail's end. Anything else (not appended, cut off, a line remote.end_here wrote
        meanwhile) is left as it is, the place where it was"""
        if not isinstance(p, dict) or p.get("file") not in self.ids:
            return
        try:
            size, n, path = int(p["size"]), int(p["len"]), self.tail_file(p["file"])
            with open(path, "rb") as f:
                f.seek(size)
                there = f.read(n)
            if len(there) == n and hashlib.sha256(there).hexdigest() == p["sha"]:
                self.at[p["file"]] = int(p["to"])
                if p.get("id"):
                    self.ids[p["file"]] = str(p["id"])
        except (OSError, KeyError, TypeError, ValueError):
            pass

    # The tools' calls

    def take_calls(self, msg):
        """A batch of calls from the host: each not yet made, or being made, is queued; one made already has its
        answer sent again (it was lost with a link). The place is kept once the batch is made"""
        if msg.get("at") == 0 and self.calls_in:
            self.calls_in = self.at["calls"] = 0     # the host's file was made again: the ids say what was made
        if msg.get("at") != self.calls_in or not isinstance(msg.get("to"), int):
            return
        self.calls_in = msg["to"]
        done = {r[0]: r[2] for r in self.results}
        todo = []
        calls = msg.get("calls")
        for c in calls if isinstance(calls, list) else []:
            if not isinstance(c, dict) or not isinstance(c.get("id"), (str, int)):
                continue        # nothing to answer it by: remote_tools there gives up on it in time
            if c["id"] in done:
                self.outbox.put((c["id"], done[c["id"]]))
            elif c["id"] not in self.busy:
                self.busy.add(c["id"])
                todo.append(c)
        self.calls.put((todo, msg["to"]))

    def make_calls(self):
        """The calls' thread: every call answered, a failure with an error result, and on to the next (#4706): a
        call that raised once ended the thread, and no later call of the run (tasks_done, inbox_post) was made"""
        while True:
            todo, to = self.calls.get()
            for c in todo:
                self.outbox.put((c["id"], self.make(c)))
            if to > self.at["calls"]:
                self.at["calls"] = to
                try:
                    self.save()
                except OSError as e:
                    log(f"saving the place: {e}")

    def make(self, c):
        try:
            result = remote_calls.apply(self.sid, c, self.host)
        except Exception as e:  # noqa: BLE001 - whatever it was, the call gets an answer
            log("call: " + "".join(traceback.format_exception_only(type(e), e)).strip())
            result = remote_calls.error(f"Nightdrive's tools on Tasks' computer failed: {e}")
        self.results = (self.results + [[c["id"], int(time.time()), result]])[-KEPT_RESULTS:]
        try:
            store.write(self.r["calls"], json.dumps({"results": self.results}, ensure_ascii=False) + "\n")
        except (OSError, TypeError, ValueError) as e:
            log(f"keeping the answer: {e}")     # a full disk: it goes now, only not again after a new link
        self.busy.discard(c["id"])
        return result

    def calls_pending(self):
        st = self.there or {}
        return bool(self.busy) or not self.outbox.empty() or int(st.get("calls") or 0) > self.at["calls"]

    def ack(self):
        """The launch time remote.launch last gave (its file's mtime): a new one is a turn to wait for"""
        try:
            at = self.r["remote"].stat().st_mtime_ns
        except OSError:
            return
        if at != self.seen:
            self.seen, self.launched = at, time.time()
            self.save()

    def adopt(self):
        """A pid file left by a mirror that ended mid-turn: this one's now, until the host says otherwise"""
        if self.f["pid"].exists() and not runs.running(self.sid):
            self.f["pid"].write_text(f"{os.getpid()}\n")

    def queue_texts(self):
        return remote.queued_texts(self.sid)

    def drop_taken(self, texts):
        """What the host's turn took, out of the queue here (the first of each: the older ones went first)"""
        def left(was):
            for t in texts:
                if t in was:
                    was.remove(t)
            return was
        message_queue.change(self.f["queue"], left)

    def apply(self, st):
        """The host's state, as Tasks reads a run here"""
        self.there = st
        self.settle_unclear(st)
        pid = f"{os.getpid()}\n"
        if st.get("running"):
            if not self.f["pid"].exists() or self.f["pid"].read_text() != pid:
                self.f["pid"].write_text(pid)
            if st.get("started"):
                os.utime(self.f["pid"], (time.time(), st["started"] / 1000))
        else:
            self.f["pid"].unlink(missing_ok=True)
        if st.get("hold") is not None:
            store.write(self.f["hold"], json.dumps({"pid": os.getpid(), "tasks": st["hold"]}, ensure_ascii=False) + "\n")
        else:
            self.f["hold"].unlink(missing_ok=True)
        # The running turn takes what is written at once (#4308): runs.say tells "sent", the thread shows what it
        # hasn't read in yet
        if st.get("running") and st.get("live"):
            if not self.f["live"].exists() or self.f["live"].read_text() != pid:
                self.f["live"].write_text(pid)
        else:
            self.f["live"].unlink(missing_ok=True)
        given = [remote_files.back(self.sid, t) for t in st.get("sent") or [] if isinstance(t, str)]
        if given:
            store.write(self.f["sent"], "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in given))
        else:
            self.f["sent"].unlink(missing_ok=True)
        if st.get("ask"):
            if self.read_json(self.f["ask"]) != st["ask"]:
                store.write(self.f["ask"], json.dumps(st["ask"], ensure_ascii=False))
        else:
            self.f["ask"].unlink(missing_ok=True)
        spec = self.read_json(self.f["spec"])
        if spec and st.get("mode") and spec.get("mode") != st["mode"]:     # a plan approved there: do from now
            spec["mode"] = st["mode"]
            store.write(self.f["spec"], json.dumps(spec, ensure_ascii=False, indent=1) + "\n")

    def settle_unclear(self, st):
        """A launch whose answer was lost (remote.launch, #4706): its prompt waits in the queue here again unless the
        host has its spec (the launch id) and didn't hold Claude, so it ran. Whoever removes the file acts on it"""
        u = self.read_json(self.r["unclear"])
        if not isinstance(u, dict):
            return
        try:
            self.r["unclear"].unlink()
        except OSError:
            return
        if st.get("launch") == u.get("launch") and (st.get("running") or st.get("hold") is None):
            return
        text = u.get("text")
        if isinstance(text, str) and text and text not in self.queue_texts():
            message_queue.requeue(self.f["queue"], [text])

    def take(self, msg):
        op = msg.get("op")
        if op == "tail":
            out = self.tail_file(msg["file"])
            if msg["at"] == 0:
                self.at[msg["file"]] = 0
            if msg["at"] != self.at[msg["file"]]:
                return
            data = remote_files.back(self.sid, msg["data"], in_json=True)
            if msg["at"] == 0:
                # The file from its start (a reset: cut there to its last turn, #4922): written whole and renamed
                # over the old copy, so a reader here never finds it gone or half there
                store.write(out, data)
            else:
                data = data.encode("utf-8")
                self.pending = {"file": msg["file"], "size": out.stat().st_size if out.exists() else 0,
                                "len": len(data), "sha": hashlib.sha256(data).hexdigest(), "to": msg["to"],
                                "id": str(msg.get("id") or "")}
                self.save()
                with open(out, "ab") as f:
                    f.write(data)
                self.pending = None
            self.at[msg["file"]] = msg["to"]
            if msg.get("id") and msg["file"] in self.ids:
                self.ids[msg["file"]] = str(msg["id"])
            self.save()
        elif op == "reset":
            # Its copy stays until the start comes again (the tail at 0 above replaces it): the window keeps the
            # last turn meanwhile, and a mirror restarted in between doesn't append to the old one (at is 0)
            self.at[msg["file"]] = 0
            self.save()
        elif op == "taken":
            self.drop_taken([remote_files.back(self.sid, t) for t in msg.get("texts") or []])
            self.at["taken"] = int(msg.get("count") or 0)
            self.save()
        elif op == "returned":
            # Given to a turn there that was stopped before Claude read it in: waiting here again, first. Only what
            # went from here (#4702): one the host made up would be the user's message, sent back with its files
            message_queue.requeue(self.f["queue"], [remote_files.back(self.sid, t)
                                                    for t in remote_files.ours(self.sid, msg.get("texts") or [])])
            self.at["returned"] = int(msg.get("count") or 0)
            self.save()
        elif op == "state":
            self.apply(msg)
        elif op == "calls":
            self.take_calls(msg)
        elif op == "answered":
            a = self.read_json(self.f["answer"])
            if a and a.get("id") == msg.get("id"):
                self.f["answer"].unlink(missing_ok=True)

    def send_news(self, p):
        """The queue when it changed (or the taken count it goes with), and an answer not yet sent"""
        now = (self.queue_texts(), self.at["taken"])
        if now != self.sent:
            # The files they name go to the host first, and they name the copies there (#4309)
            send(p, {"op": "queue", "texts": remote_files.sent_all(self.host, self.sid, now[0]),
                     "seen": now[1]})
            self.sent = now
        a = self.read_json(self.f["answer"])
        if a and a.get("id") != self.answer_sent:
            send(p, {"op": "answer", "answer": remote_files.carry_answer(self.host, self.sid, a)})
            self.answer_sent = a.get("id")
        while not self.outbox.empty():
            cid, result = self.outbox.get()
            send(p, {"op": "result", "id": cid, "result": result})

    def over(self):
        """The run has ended there, nothing waits here, and no launch came for IDLE s"""
        st = self.there or {}
        return (self.there is not None and not st.get("running") and st.get("hold") is None
                and not self.queue_texts() and not self.f["answer"].exists() and not self.calls_pending()
                and time.time() - self.launched > IDLE)

    def stopped(self):
        """Stop ended the run here, its host out of reach (remote.end_here)"""
        return self.r["stopped"].exists()

    def session(self):
        """One connection, until the run is over or stopped here (True) or the link fails (False)"""
        p = remote.connect(self.host, ["serve", {"sid": self.sid, **self.at,
                                                 **{k + "_id": v for k, v in self.ids.items()}}])
        inbox = queue.Queue()
        got = [time.time()]         # when bytes last came

        def read():
            # In pieces, not by lines: what comes of a long line shows the link alive (#4706)
            fd, buf = p.stdout.fileno(), bytearray()
            while True:
                try:
                    chunk = os.read(fd, READ)
                except OSError:
                    break
                if not chunk:
                    break
                got[0] = time.time()
                start = len(buf)
                buf += chunk
                at = buf.find(b"\n", start)
                while at >= 0:
                    line = bytes(buf[:at])
                    del buf[:at + 1]
                    try:
                        inbox.put(json.loads(line))
                    except ValueError:
                        pass
                    at = buf.find(b"\n")
            inbox.put(None)
        threading.Thread(target=read, daemon=True).start()
        said = []       # ssh's and the host's last complaints, for the log when the link ends

        def complaints():
            # Read whoever writes: a host that says much on stderr (a login banner, warnings) filled the pipe, and
            # ssh stopped, the run's events with it (#4709)
            for line in p.stderr:
                said[:] = (said + [line.decode("utf-8", "replace").rstrip()])[-5:]
        threading.Thread(target=complaints, daemon=True).start()
        self.sent = self.answer_sent = None
        # The host's place is the calls made (the rest come again), and the newest answers go once more, as one
        # may have been lost with the last link
        self.calls_in = self.at["calls"]
        for cid, at, result in self.results:
            if time.time() - at < RESEND:
                self.outbox.put((cid, result))
        heard = time.time()
        idle_since = None
        self.heard = False
        try:
            while True:
                self.ack()
                try:
                    msg = inbox.get(timeout=POLL)
                except queue.Empty:
                    msg = {}
                if msg is None:
                    if said:
                        log(f"the link ended: {said[-1]}")
                    return False
                if self.stopped():
                    return True
                if msg:
                    heard, self.heard = time.time(), True
                    self.last_heard = heard
                    try:
                        self.take(msg)
                    except (KeyError, TypeError, ValueError, AttributeError) as e:
                        log(f"a message it couldn't take: {e!r}")      # one bad line doesn't end the mirror
                    continue            # what else has come first, then the news
                if time.time() - max(heard, got[0]) > SILENT:
                    return False
                self.send_news(p)
                if self.over():
                    idle_since = idle_since or time.time()
                    if time.time() - idle_since > POLL * 3:
                        return True
                else:
                    idle_since = None
        except (BrokenPipeError, OSError) as e:
            log(f"connection: {e}")
            return False
        finally:
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(timeout=5)
            except Exception:  # noqa: BLE001 - it goes either way
                p.kill()

    def given_up(self):
        """The host out of reach for GIVE_UP and nothing here showing its run (#4706)"""
        return (time.time() - max(self.last_heard, self.launched) > GIVE_UP and not self.f["pid"].exists()
                and not self.f["hold"].exists())

    def finish(self):
        """Ends as the run did: nothing left here that says it runs"""
        for k in ("pid", "hold", "ask", "live", "sent"):
            self.f[k].unlink(missing_ok=True)


def send(p, obj):
    p.stdin.write((json.dumps(obj) + "\n").encode("ascii"))     # ASCII: a lone surrogate is no error (#4709)
    p.stdin.flush()


def main(sid):
    # The mirrored conversation is its user's alone (#4707). What it runs for the host's tool calls gets the user's
    # umask back (remote_calls: a worktree, a task's file)
    private.umask()
    private.folder(runs.RUNS)
    lock = open(remote.files(sid)["lock"], "a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return              # another mirror keeps it
    m = Mirror(sid)
    m.adopt()
    fails = 0
    while not m.stopped():
        m.ack()
        if m.given_up():
            log(f"{m.host} out of reach for {int(GIVE_UP)} s: given up")
            break
        tried = time.time()
        try:
            if m.session():
                m.ack()
                if m.stopped() or m.over():     # no launch came as the connection closed
                    break
                continue
            if m.heard:
                fails = 0           # it was connected: the next try comes soon
        except (OSError, ValueError) as e:
            log(str(e))
        wait = BACKOFF[min(fails, len(BACKOFF) - 1)]
        fails += 1
        end = time.time() + wait
        while time.time() < end and not m.stopped():
            m.ack()
            if m.launched > tried:
                fails = 0           # a new launch: connect now. Not one tried already: its host out of reach, all the
                break               # tries went in its first second, and the next came a minute later (#5024)
            time.sleep(POLL)
    m.finish()


if __name__ == "__main__":
    main(sys.argv[1])
