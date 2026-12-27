"""One round of a follow-up (#5540): `followup fire ID` runs it from the row's timer. Imported by `followup`, which hands
itself over as `host` (its rows(), arm(), disarm(), constants), so a test's patch there counts here too.

The round is an Ask Claude turn of its own mode (ask-claude --round, ask-claude.d/setup.sh's system prompt): started in
the row's conversation, or a new one the row then keeps, and waited on here until its end line is in the
conversation's events.jsonl. Claude begins its answer with a mark: DONE (the end it was told of has come, or there is
nothing left to follow) or QUIET (nothing the user would want to hear); news has none. News, and the end, come as a
notification whose Open shows the conversation in a window (--notify phone: on the phone too), or as an Inbox message (--notify inbox); a quiet round
says nothing, unless it was the last, which says the follow-up has ended. The marks are left out of what is shown
(AskClaudeEvents.js reads the same two).

The row stays while its round runs (state due), so the list shows it and a cancel meanwhile is kept: the round's end
re-arms it only if it is still there. A round runs however late its timer comes; only the next one is held to the end. A conversation busy with the user's own turn is tried again in RETRY minutes,
without counting a round.
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.append(os.path.realpath(os.path.join(HERE, "../../signals")))
import phone_notify  # noqa: E402

ASK = os.path.join(HERE, "ask-claude")
INBOX = os.path.join(HERE, "../../../bin/nightdrive")
ASK_STATE = os.path.expanduser(os.path.join(os.environ.get("XDG_STATE_HOME") or "~/.local/state", "nightdrive/ask"))
MARKS = {"[done]": "done", "[quiet]": "quiet"}   # the answer's first word; AskClaudeEvents.js strips the same
RETRY = 5               # minutes until a round whose conversation was busy tries again
WAIT = 900 + 120        # seconds a round is waited on: ask-claude's LIMIT, and its start
POLL = 3
SHOWN = 1500            # characters of the answer in a notification
APP, ICON = "Claude", "lucide:bot"


def events_path(conv):
    return os.path.join(ASK_STATE, conv, "events.jsonl")


def line_count(path):
    try:
        with open(path, "rb") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def read_from(path, start):
    """The events after line `start`, parsed; a broken line is passed over."""
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i >= start:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def outcome(evs):
    """A round's events → (status, answer): the end line's status and the turn's result, or (None, "") before its end."""
    end = next((e for e in reversed(evs) if isinstance(e, dict) and e.get("type") == "nightdrive_end"), None)
    if not end:
        return None, ""
    result = next((e for e in reversed(evs) if isinstance(e, dict) and e.get("type") == "result"), {})
    return str(end.get("status") or "error"), str(result.get("result") or end.get("message") or "")


def mark(answer):
    """The answer → (done|quiet|news, the answer without its mark)."""
    t = answer.lstrip()
    for m, said in MARKS.items():
        if t.lower().startswith(m):
            return said, t[len(m):].lstrip()
    return "news", t


def round_prompt(r):
    """What the conversation shows as the round's request, and Claude reads: which round, how often, until what."""
    n = r.get("runs", 0) + 1
    parts = []
    if r.get("every"):
        parts.append(f"round {n} of at most {r['max']}")
    if r.get("until"):
        parts.append("until: " + r["until"])
    return "Follow-up" + (" (" + ", ".join(parts) + ")" if parts else "") + ": " + r["prompt"]


def start(r, text):
    """ask-claude --round → (exit code, the conversation's id or None, its events' line count before the turn)."""
    conv = r.get("conv")
    resume = conv if conv and os.path.exists(events_path(conv)) else None
    before = line_count(events_path(resume)) if resume else 0
    p = subprocess.run([ASK, "--round", r["id"], *(["--resume", resume] if resume else []), "--", text],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    try:
        said = json.loads((p.stdout.strip().splitlines() or ["{}"])[-1])
    except ValueError:
        said = {}
    return p.returncode, said.get("id") or said.get("error"), before


def wait(conv, before, deadline):
    while time.monotonic() < deadline:
        status, answer = outcome(read_from(events_path(conv), before))
        if status:
            return status, answer
        time.sleep(POLL)
    return "timeout", ""


def tell(r, conv, title, body):
    """News or the end: a notification with Open (the conversation in a window), or an Inbox message."""
    body = body.replace("**", "").replace("`", "")
    if r.get("notify") == "inbox":
        subprocess.run([INBOX, "inbox", "post", title, "--body", body + "\n\n(Ask Claude › its history)",
                        "--app", "Ask Claude"], capture_output=True, stdin=subprocess.DEVNULL)
        return
    if r.get("notify") == "phone" and not phone_notify.send(title, body, "claude", "followup-" + r["id"], src="followup"):
        print("not on the phone: the signal bus didn't take it")
    if len(body) > SHOWN:
        body = body[:SHOWN] + "…"
    note = ["notify-send", "-a", APP, "-i", ICON, "-h", "string:x-dunst-stack-tag:followup-" + r["id"]]
    if not conv:
        subprocess.run([*note, "--", title, body], capture_output=True)
        return
    # Waited on apart from this round's service, which is stopped as it returns, and its processes with it
    # Its buttons before "$@": that ends in -- TITLE BODY, and notify-send refuses options after it
    script = ('a=$(timeout 1800 notify-send -A default=Open -A open=Open -w "$@"); '
              '[[ $a == default || $a == open ]] && exec qs ipc call askClaudeWindows open "$0"')
    subprocess.run(["systemd-run", "--user", "--collect", "--quiet", "-E", "PATH", "--", "bash", "-c", script, conv,
                    *note[1:], "--", title, body], capture_output=True)


def fire(host, rid):
    # A round runs when its timer comes, however late (asleep, logged out, its conversation busy): its time was within
    # the follow-up's; settle() then decides whether another one comes
    with host.rows() as rs:
        r = next((x for x in rs if x["id"] == rid), None)
        if not r or r.get("state") == "due":
            return   # cancelled, or its round runs already
        r["state"] = "due"
    code, conv, before = start(r, round_prompt(r))
    if code == 4:   # the user's own turn runs in its conversation: again soon, not counted
        settle(host, rid, None, retry=True)
        return
    if code != 0 or not conv:
        tell(r, r.get("conv"), "Follow-up couldn't run",
             ("Claude's tools aren't set up" if conv == "notools" else (conv or "Ask Claude didn't start")) +
             ": " + r["prompt"])
        settle(host, rid, r.get("conv"), counted=True)
        return
    status, answer = wait(conv, before if conv == r.get("conv") else 0, time.monotonic() + WAIT)
    said, text = mark(answer) if status == "done" else ("error", answer)
    print(f"follow-up {rid}: {status} {said}")
    last = settle(host, rid, conv, counted=True, finished=said == "done")
    if said == "done":
        tell(r, conv, "Follow-up done", text or r["prompt"])
    elif said == "news":
        tell(r, conv, "Follow-up: " + r["prompt"][:80], text)
    elif status in ("error", "timeout"):
        tell(r, conv, "Follow-up round failed", (text or status) + "\n" + r["prompt"])
    elif last and said == "quiet":
        tell(r, conv, "Follow-up ended", "Its last round had nothing new: " + r["prompt"])


def settle(host, rid, conv, retry=False, counted=False, finished=False):
    """After a round: the row counted, its conversation kept, and armed for the next round, or gone (its last round, its
    end met, its time up). A row cancelled meanwhile stays gone. → True when this was its last round."""
    now = time.time()
    with host.rows() as rs:
        r = next((x for x in rs if x["id"] == rid), None)
        if not r:
            return False
        r.pop("state", None)
        if conv:
            r["conv"] = conv
        if retry:
            r["at"] = int(now + RETRY * 60)
        else:
            r["runs"] = r.get("runs", 0) + (1 if counted else 0)
            nxt = r["at"]
            if r.get("every"):
                step = r["every"] * 60
                while nxt <= now:   # after a sleep or a long round: the next one to come, not each one missed
                    nxt += step
            if finished or not r.get("every") or r["runs"] >= r["max"] or nxt > r["ends"]:
                rs.remove(r)
                host.disarm(rid)
                return True
            r["at"] = int(nxt)
        ok, err = host.arm(r)
    if not ok:   # kept, so the list shows it and the next login's restore arms it again; the user hears why
        print(f"follow-up {rid}: its timer didn't start: {err}")
        tell(r, conv or r.get("conv"), "Follow-up paused", "Its next round's timer didn't start (" +
             (err or "systemd-run failed") + "); it comes back at the next login: " + r["prompt"])
    return False
