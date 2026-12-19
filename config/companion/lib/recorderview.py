"""Companion's Recorder view on the computer (#5511, protocol.md › Recorder): Recorder's recordings and their transcripts,
read through its own tools (plugins/recorder/lib), and the phone's recordings taken in when there is no Hub.

    GET  /api/recorder                       {"recordings": [entry], "installed"}, newest first
    GET  /api/recorder/NAME                  the entry with "transcript": its text (null while there is none)
    GET  /api/recorder/NAME/audio            the WAV, in byte ranges for the page's <audio> (media.py)
    POST /api/recorder/upload?device=D&name=N   the body, an m4a the app recorded, taken in (incoming.py put)

An entry is {name, seconds, made (epoch seconds), state: done|transcribing|recorded, snippet (the transcript's start),
audio (its URL)}. The app answers the same paths itself, for its own recordings with the computer's transcripts
(the iOS app's RecorderAPI), with the states waiting and sent before a computer took one in.
"""
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[3]
LIB = REPO / "plugins/recorder/lib"
SNIPPET = 160               # characters of the transcript the list shows
TIME = re.compile(r"^\[\d+:\d\d(?::\d\d)?\]\s*")
UPLOAD_MAX = 512 * 1024 * 1024       # incoming.MAX_BYTES

# The demo's recordings (`companion serve --demo`, the website's pictures): made up, with nothing to play
DEMO = [("2026-12-19 08.42 iPhone", 94.0, 3 * 3600, "done",
         "[00:00] Idea for the bottom bar: show the next meeting's room beside its time, and let a tap open the "
         "invitation.\n\n[01:02] And Recorder's list could group by day."),
        ("Standup notes", 512.5, 26 * 3600, "done",
         "[00:00] Yesterday the Hub's big files, today Companion's Recorder.\n\n[04:10] Blocked on nothing."),
        ("2026-12-20 07.55 iPad", 41.2, 600, "transcribing", None)]


def run(script, *args, timeout=20):
    # --json first: after a "--" every word is a name (recordings.split_args)
    done = subprocess.run(["python3", str(LIB / script), "--json", *args], capture_output=True, text=True,
                          timeout=timeout, stdin=subprocess.DEVNULL)
    if done.returncode != 0:
        raise OSError(done.stderr.strip() or f"{script} failed")
    return json.loads(done.stdout)


def snippet(text):
    """The transcript's first words, its [mm:ss] marks left out."""
    words = " ".join(TIME.sub("", line).strip() for line in (text or "").splitlines() if line.strip())
    return words if len(words) <= SNIPPET else words[:SNIPPET].rsplit(" ", 1)[0] + "…"


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace") if path else None
    except OSError:
        return None


def entry(rec, busy):
    text = read_text(rec.get("transcript"))
    state = "done" if text is not None else "transcribing" if rec["name"] in busy else "recorded"
    try:
        made = int(datetime.fromisoformat(rec["modified"]).timestamp())
    except (KeyError, ValueError):
        made = 0
    return {"name": rec["name"], "seconds": rec.get("duration") or 0, "made": made, "state": state,
            "snippet": snippet(text), "audio": "/api/recorder/" + quote(rec["name"], safe="") + "/audio"}, text


def busy_names():
    try:
        return {j["name"] for j in run("transcribe.py", "status").get("jobs", []) if j.get("state") != "failed"}
    except (OSError, ValueError, subprocess.SubprocessError):
        return set()


def demo(now, name=None):
    items = [({"name": n, "seconds": s, "made": int(now - ago), "state": st, "snippet": snippet(t),
               "audio": None}, t) for n, s, ago, st, t in sorted(DEMO, key=lambda d: d[2])]     # newest first
    if name is None:
        return 200, {"recordings": [e for e, _ in items], "installed": True}
    for e, t in items:
        if e["name"] == name:
            return 200, dict(e, transcript=t)
    return 404, {"error": "No such recording"}


def get(parts, demo_mode=False, now=0):
    """(code, body); body is (path, ctype) for the audio."""
    if demo_mode:
        return demo(now, parts[0] if parts else None) if len(parts) < 2 else (404, {"error": "The demo has no sound"})
    if not (LIB / "recordings.py").is_file():
        return 200, {"recordings": [], "installed": False}
    try:
        if not parts:
            busy = busy_names()
            recs = run("recordings.py", "list").get("recordings", [])
            return 200, {"recordings": [entry(r, busy)[0] for r in recs], "installed": True}
        rec = run("recordings.py", "info", "--", parts[0])
        if len(parts) == 2 and parts[1] == "audio":
            return 200, (rec["path"], "audio/wav")
        if len(parts) != 1:
            return 404, {"error": "No such page"}
        e, text = entry(rec, busy_names())
        return 200, dict(e, transcript=text)
    except OSError as e:
        return 404, {"error": str(e)}
    except (ValueError, subprocess.SubprocessError) as e:
        return 500, {"error": f"Recorder didn't answer: {e}"}


def upload(device, name, size, stream):
    """(code, body): the app's recording, read from stream (size bytes), taken in by Recorder."""
    if not (LIB / "incoming.py").is_file():
        return 404, {"error": "This computer has no Recorder"}
    if not 0 < size <= UPLOAD_MAX:
        return 413, {"error": "Too long"}
    proc = subprocess.Popen(["python3", str(LIB / "incoming.py"), "put", "--json", "--", device or "", name or "",
                             str(size)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    left = size
    try:
        while left > 0:
            chunk = stream.read(min(1 << 20, left))
            if not chunk:
                break
            proc.stdin.write(chunk)
            left -= len(chunk)
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass                # it refused the name and stopped reading: its answer says why
    try:
        out, err = proc.communicate(timeout=600)
    except subprocess.TimeoutExpired:
        proc.kill()
        return 500, {"error": "Taking it in took too long"}
    if proc.returncode != 0:
        # incoming.py says why: a name it won't take, a body cut short, its own recording not taken in
        return 400, {"error": err.decode(errors="replace").strip() or "Recorder couldn't take it in"}
    if left > 0:
        return 400, {"error": "The recording came only in part"}
    try:
        return 200, json.loads(out or b"{}")
    except ValueError:
        return 500, {"error": "Recorder's answer wasn't readable"}
