#!/usr/bin/env python3
"""Pictures and files pasted into a message to a run on another computer (#4309, remote.py): a message names them by
a path here ("[Image: /…/pasted-….png]", "[File: /…/notes.pdf]", kit/ClaudePasted.js), which Claude there can't
read. carry() copies each file the message names that is on this computer to the host first, over the same ssh
connection as the rest (remote_agent's put: ~/.cache/nightdrive/pasted/SID/ there) and names the copy instead; one
that can't go says so ("[Image not copied: name – reason]") rather than giving a dead path.

Only a file the user gave the session's task or project manager goes (given_files.py, #4702): the host may put any
such line in what reaches it again (a message it gives back, a tasks_message, a task's note, a question's choice), and
got any file this user can read. One not given stays as the line names it, a path the host can't read.

SID.carried.json keeps what went (path here → path there, with the file's size and time), so the mirror, which sends
the queue again on every change, copies a file once, and back() turns the host's paths into this computer's again in
what comes back (what the turn took, the transcript), so the thread shows the picture from here. It keeps what was
sent too (sent_all), so a message the host gives back is taken only when it went from here (ours).
"""

import base64
import hashlib
import json
import os
import re
import subprocess

import given_files
import remote
import runs
import store

MARK = given_files.MARK
MAX_BYTES = 100 << 20     # a file bigger than this isn't copied (it goes base64 on one connection)
TIMEOUT = 300             # s: one message's files
KEPT_TEXTS = 100          # messages sent changed, kept to know them again when the host says it took them
KEPT_SENT = 300           # the newest messages sent, by their hash: what the host may give back
MAX_PARTS = 60            # blank-line pieces of a text given back tried as joined messages; past it, whole only


def kept(sid):
    """{files: {path here: {there, stamp}}, texts: {message as sent: as written here}, sent: [hash, …]}"""
    try:
        got = json.loads(remote.files(sid)["carried"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = None
    got = got if isinstance(got, dict) else {}
    out = {k: got.get(k) if isinstance(got.get(k), dict) else {} for k in ("files", "texts")}
    out["sent"] = got.get("sent") if isinstance(got.get("sent"), list) else []
    return out


def save(sid, k):
    k["texts"] = dict(list(k["texts"].items())[-KEPT_TEXTS:])
    k["sent"] = k["sent"][-KEPT_SENT:]
    runs.RUNS.mkdir(parents=True, exist_ok=True)
    store.write(remote.files(sid)["carried"], json.dumps(k, ensure_ascii=False) + "\n")


def remote_name(path):
    """The copy's name there: the name with only safe characters (so the path is the same in the host's JSON as in
    a message, and back() finds it), after a short hash of the path here, so two files of one name don't meet"""
    base = os.path.basename(path)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "file"
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:8] + "-" + safe[-80:]


def stamp(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


def put(host, sid, paths):
    """The files copied to the host: {path here: path there}, or ValueError"""
    p = remote.connect(host, ["put", {"sid": sid}])
    try:
        for path in paths:
            with open(path, "rb") as f:
                p.stdin.write((json.dumps({"name": remote_name(path)}) + "\n").encode("utf-8"))
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    p.stdin.write((json.dumps({"data": base64.b64encode(chunk).decode("ascii")}) + "\n").encode("ascii"))
        p.stdin.close()
        out, err = p.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        p.kill()
        raise ValueError(f"{host} didn't take them in {TIMEOUT} s")
    except BrokenPipeError:
        p.kill()
        raise ValueError(remote.unreachable(host, p))
    except OSError:         # a file that went or can't be read
        p.kill()
        raise
    for raw in reversed(out.decode("utf-8", "replace").splitlines()):
        try:
            got = json.loads(raw)
        except ValueError:
            continue
        if isinstance(got, dict):
            if got.get("error"):
                raise ValueError(got["error"])
            there = got.get("paths") or []
            if len(there) == len(paths):
                return dict(zip(paths, there))
    said = err.decode("utf-8", "replace").strip().splitlines()
    raise ValueError(said[-1] if said else "no answer")


def carry(host, sid, text):
    """text with each file it names here copied to the host and named by its path there"""
    if not isinstance(text, str) or "[" not in text:
        return text
    found = [m.group(3) for m in MARK.finditer(text)]
    if not found:
        return text
    k = kept(sid)
    went = k["files"]
    given = set(given_files.held(given_files.of_session(sid)))
    failed, need = {}, []
    for path in dict.fromkeys(found):
        if not os.path.isfile(path):
            continue        # not a file here: a path there already (a message given back), or one typed
        if path not in given and path not in went:
            continue        # not the user's to give: not even whether it can be read is told
        try:
            now = stamp(path)
        except OSError as e:
            failed[path] = e.strerror or str(e)
            continue
        if path in went and went[path].get("stamp") == now:
            continue        # there already, as it is: named by its copy, nothing more goes
        if path not in given:
            continue        # changed since it went, and not given (one that went before #4702): its copy stays as it was
        if now[0] > MAX_BYTES:
            failed[path] = f"over {MAX_BYTES >> 20} MB"
            continue
        need.append(path)
    if need:
        try:
            for path, there in put(host, sid, need).items():
                went[path] = {"there": there, "stamp": stamp(path)}
        except (OSError, ValueError) as e:
            for path in need:
                failed[path] = str(e) or "the copy failed"

    def swap(m):
        lead, kind, path, tail = m.groups()
        if path in failed:
            return f"{lead}[{kind} not copied: {os.path.basename(path)} – {failed[path]}]{tail}"
        if path in went:
            return f"{lead}[{kind}: {went[path]['there']}]{tail}"
        return m.group(0)
    out = MARK.sub(swap, text)
    if out != text:
        k["texts"].pop(out, None)
        k["texts"][out] = text
        save(sid, k)
    return out


def digest(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]


def sent_all(host, sid, texts):
    """The texts carried (carry), and kept as sent: the host may give these back, no other"""
    out = [carry(host, sid, t) for t in texts]
    k = kept(sid)
    new = [h for h in (digest(t) for t in out if isinstance(t, str)) if h not in k["sent"]]
    if new:
        k["sent"] += new
        save(sid, k)
    return out


def joined(text, known):
    """Whether text is one or more texts known(…) joined by a blank line: the host's turn takes all that waits as one
    prompt (turn.take_queue) and gives that back whole"""
    parts = text.split("\n\n")
    if len(parts) > MAX_PARTS:
        return known(text)
    covered = [True] + [False] * len(parts)        # covered[i]: parts[:i] are known texts, one after another
    for i in range(len(parts)):
        if covered[i]:
            for j in range(i + 1, len(parts) + 1):
                covered[j] = covered[j] or known("\n\n".join(parts[i:j]))
    return covered[-1]


def ours(sid, texts):
    """Of the texts the host gives back, those it was sent from here: one it made up would wait in the queue as the
    user's, and go to it again with the files its lines name"""
    sent = set(kept(sid)["sent"])
    return [t for t in texts if isinstance(t, str) and joined(t, lambda part: digest(part) in sent)]


def sent_here(sid, text):
    """Whether a run's prompt, as the thread shows it (back), went from here: always for a run here. The host writes
    a remote run's events, and a failed prompt of its own would show as the user's with Retry, which gives its files"""
    if not remote.folder_of(sid):
        return True
    k = kept(sid)
    sent, written = set(k["sent"]), set(k["texts"].values())
    return isinstance(text, str) and joined(text, lambda part: part in written or digest(part) in sent)


def carry_answer(host, sid, answer):
    """An answer (Allow/Deny, runs.answer) with the files in its words and chosen answers carried"""
    out = dict(answer)
    if isinstance(out.get("said"), str):
        out["said"] = carry(host, sid, out["said"])
    if isinstance(out.get("answers"), dict):
        out["answers"] = {k: carry(host, sid, v) for k, v in out["answers"].items()}
    return out


def back(sid, text, in_json=False):
    """A message the host gives back (what its turn took) as it was written here; in other text (in_json: a piece of
    JSON lines, a path written as JSON writes it) the host's paths as this computer's"""
    if not isinstance(text, str) or "[" not in text or (in_json and "/pasted/" not in text):
        return text
    k = kept(sid)
    if not in_json and text in k["texts"]:
        return k["texts"][text]
    for path, v in k["files"].items():
        there = v.get("there")
        if there and there in text:
            text = text.replace(there, json.dumps(path, ensure_ascii=False)[1:-1] if in_json else path)
    return text
