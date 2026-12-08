#!/usr/bin/env python3
"""Mail's signals on Nightdrive's signal bus (docs/signals.md, Dashboard #3756): what rules and `nightdrive signals
watch` see of mail. The catalogue entries are in ../signals.json.

    signal_emit.py new      mail.new for each message that is new since the last run (`nightmail notify`, notmuch's
                            post-new hook, runs it first: before #3733's rules file mail away and notify.py tags it)
    signal_emit.py failed ACCOUNT < ERRORS    mail.sync.failed (nightmail's fetch, when mbsync fails: its stderr)

mail.sent and mail.send.failed come from compose.send through sent() and send_failed() below.

What "new" means is watch.py's: notmuch has no arrival time and lastmod changes with any tag, so a message is new when
it changed since the last run (lastmod), is dated at most SLACK ago, isn't yours, a draft or in Spam or Trash, and
wasn't announced before (the state keeps the ids of the last days). The first run only takes note of what is there:
an inbox synced for the first time doesn't flood the bus.

A message that wakes Claude's mail watches carries their rule ids in `watches` (watch_rules.py, #3763): their rules
fire on it, and with no bus to take it they are run from here.

Sending never waits: one datagram per message to the bus's emit socket, and with no bus nothing is sent but the
messages still count as seen, so they don't come later when they are read. The hook runs inside the fetch's lock, so
this is two notmuch calls, whatever came.
"""

import contextlib
import email.utils
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid

STATE = os.path.expanduser("~/.local/state/nightdrive/mail-signals.json")
SLACK = 86400          # seconds a new message may be dated before now (clocks, slow servers): watch.py's
KEEP = 3 * 86400       # how long an announced id is remembered: past SLACK, a message can't be new again
SEEN_MAX = 5000        # ids remembered at most
EACH_MAX = 20          # signals one run sends, the newest: the bus passes 20 a second of a topic, and more is an
                       # inbox synced anew, not news (the rest count as seen)
NOT_NEWS = {"Spam", "Trash"}   # Mail's folders (empty.py) whose arrivals aren't news: a server's spam filter
FIELD_MAX = 300        # characters of a header in a signal
SRC = "mail"
CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
QUERY_ID = re.compile(r'id:("(?:[^"]|"")*"|\S+)')


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def socket_path():
    """The bus's emit socket, or None without XDG_RUNTIME_DIR: the session and its units always have it, a test's bare
    environment doesn't, and must not reach the user's bus through /run/user/UID (#3816)"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "emit.sock") if base else None


def send(topic, data, key=None):
    """One signal to the bus; False when it isn't running. The broker fills in what is missing (v, ts)."""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    path = socket_path()
    if path is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def muted(topic):
    """Whether the user muted TOPIC's default notification (`nightdrive rules mute default:TOPIC`): Nightdrive's
    rules_defaults.muted, read here so Mail needs nothing more of Nightdrive's"""
    try:
        with open(os.path.expanduser("~/.local/state/nightdrive/rules-defaults.json"), encoding="utf-8") as f:
            return "default:" + topic in json.load(f).get("muted", [])
    except (OSError, ValueError, AttributeError, TypeError):
        return False


def clean(text):
    text = CONTROL.sub(" ", str(text or "")).strip()
    return text if len(text) <= FIELD_MAX else text[:FIELD_MAX].rstrip() + "…"


@contextlib.contextmanager
def store():
    """The state ({rev, seen: {id: date}}), locked: a fetch by push and the timer's may end close together."""
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(STATE, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not isinstance(data.get("seen"), dict):
                raise ValueError
        except (OSError, ValueError):
            data = {"rev": None, "seen": {}}
        yield data
        tmp = STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, STATE)


def revision():
    """The database's revision now: `notmuch count --lastmod` prints count, uuid and revision."""
    return int(notmuch("count", "--lastmod", "*").split()[-1])


def candidates(rev, since):
    """The infix query of what may be new: changed since rev, dated since since, not yours, not a draft."""
    return f"lastmod:{rev}.. and date:@{since}.. and not tag:sent and not tag:draft"


def threads(query):
    """{message id: thread id} of the matching messages: search's summary names each thread's matching ones."""
    out = {}
    for t in json.loads(notmuch("search", "--format=json", "--output=summary", query) or "[]"):
        matched = (t.get("query") or [None])[0] or ""
        for m in QUERY_ID.findall(matched):
            out[m[1:-1].replace('""', '"') if m.startswith('"') else m] = "thread:" + t["thread"]
    return out


def messages(query):
    """The matching messages' nodes (headers, filename, timestamp), oldest first."""
    found = []

    def walk(node):
        if isinstance(node, dict) and "headers" in node:
            found.append(node)
        elif isinstance(node, list):
            for n in node:
                walk(n)
    walk(json.loads(notmuch("show", "--format=json", "--body=false", "--entire-thread=false", query) or "[]"))
    return sorted(found, key=lambda m: m.get("timestamp", 0))


def place(files, root, accounts):
    """(account, folder) of a message's file: …/<account's maildir>/<folder>/cur/<file>."""
    for path in files if isinstance(files, list) else [files]:
        rel = os.path.relpath(path, root).split(os.sep) if root else []
        if len(rel) >= 4 and rel[0] != "..":
            return accounts.get(rel[0], rel[0]), "/".join(rel[1:-2])
    return "", ""


def accounts():
    """{maildir: account id} from Mail's account file (compose.py's), {} without one."""
    try:
        import compose
        return {acc["maildir"]: name for name, acc in compose.accounts().items() if acc.get("maildir")}
    except (SystemExit, OSError, ValueError, KeyError):
        return {}


def data_of(m, thread, root, accs):
    h = m.get("headers", {})
    name, addr = email.utils.parseaddr(h.get("From", ""))
    account, folder = place(m.get("filename", []), root, accs)
    return {"from": clean(addr or h.get("From", "")), "name": clean(name), "to": clean(h.get("To", "")),
            "subject": clean(h.get("Subject", "")), "thread": thread, "folder": folder, "account": account,
            "id": m.get("id", "")}


def new():
    now = int(time.time())
    watches()     # the old watches into the rules, caught up, before this run's state (the first one sends nothing)
    with store() as state:
        rev, last = revision(), state.get("rev")
        state["rev"] = rev
        if not isinstance(last, int):
            # The first run: what is there now is the baseline, not news
            ids = notmuch("search", "--output=messages", f"date:@{now - SLACK}..").split()
            state["seen"] = {i.removeprefix("id:"): now for i in ids[-SEEN_MAX:]}
            return 0
        seen = state["seen"]
        query = candidates(last, now - SLACK)
        fresh = [m for m in messages(query) if m.get("id") and m["id"] not in seen]
        sent = 0
        if fresh:
            tids = threads(query)
            root = notmuch("config", "get", "database.path").strip()
            accs = accounts()
            news = [d for d in (data_of(m, tids.get(m["id"], ""), root, accs) for m in fresh)
                    if d["folder"] not in NOT_NEWS]
            news = news[-EACH_MAX:]
            mark_watches(news)
            bus = True
            for d in news:
                bus = bus and send("mail.new", d, key=d["id"])
                if bus:
                    sent += 1
                elif d.get("watches"):
                    run_watches(d)
            if sent:
                invitations([d["id"] for d in news])
            for m in fresh:
                seen[m["id"]] = int(m.get("timestamp") or now)
        state["seen"] = dict(sorted(((k, v) for k, v in seen.items() if v >= now - KEEP),
                                    key=lambda kv: kv[1])[-SEEN_MAX:])
    return sent


def watches():
    """watch_rules, with the old watches moved in first (watch_migrate.py); None when they can't be read: mail.new
    goes on without them."""
    try:
        import watch_migrate
        import watch_rules
        watch_migrate.run()
        return watch_rules
    except Exception as e:   # noqa: BLE001 - the hook's signals go on whatever the watches' files hold
        print(f"signal_emit.py: watches: {e}", file=sys.stderr)
        return None


def mark_watches(news):
    """Each new message's `watches`: the rule ids of the mail watches it wakes (watch_rules.py, #3763)."""
    w = watches()
    if w is None:
        return
    for mid, rids in w.matching([d["id"] for d in news]).items():
        for d in news:
            if d["id"] == mid:
                d["watches"] = rids


def run_watches(d):
    """A watched message the bus didn't take (it isn't running): its watches' rules run from here, claimed as the
    bus's runner claims them, so each still wakes once."""
    import watch_rules
    by_id = {r["id"]: r for r in watch_rules.rules()}
    for rid in d["watches"]:
        if rid in by_id:
            watch_rules.run_here(by_id[rid], d)


def invitations(mids):
    """calendar.invitation for the new messages that bring one (invitation_signal.py): never in the way of the hook"""
    try:
        import invitation_signal
        invitation_signal.announce(mids, send, clean)
    except Exception as e:   # noqa: BLE001 - Calendar's answer is a stranger's file read: whatever it does, mail goes on
        print(f"signal_emit.py: invitations: {e}", file=sys.stderr)


def sent(msg, account, msgid):
    """mail.sent for a message just sent and filed in Sent (compose.send): never in the way of the sending."""
    try:
        import ids
        thread = notmuch("search", "--output=threads", "--exclude=false", "--query=sexp", ids.message(msgid)).split()
        send("mail.sent", {"to": clean(", ".join(filter(None, [msg.get("To", ""), msg.get("Cc", "")]))),
                           "subject": clean(msg.get("Subject", "")), "thread": thread[0] if thread else "",
                           "account": account, "id": msgid}, key=msgid)
    except (OSError, subprocess.CalledProcessError, ValueError):
        pass


def send_failed(f, account, error):
    """mail.send.failed for a message that didn't go (compose.send, the window's or mail_send's): never in the way of
    saying so. Mail's notification of it is its own (app/Outbox.qml, the catalogue's shown_by)."""
    try:
        send("mail.send.failed", {"to": clean(", ".join(filter(None, [f.get("to", ""), f.get("cc", "")]))),
                                  "subject": clean(f.get("subject", "") or "(no subject)"), "account": clean(account),
                                  "error": clean(error)})
    except (OSError, ValueError, TypeError):
        pass


def failed(account, errors):
    """The sync's failure: ACCOUNT is what was fetched (mbsync's channels, or all), the error its last line."""
    lines = [l for l in errors.splitlines() if l.strip()]
    error = lines[-1] if lines else "mbsync failed"
    send("mail.sync.failed", {"account": clean(account), "error": clean(error)}, key=clean(account) or None)


def main(argv):
    if argv[:1] == ["new"]:
        new()
    elif argv[:1] == ["failed"] and len(argv) == 2:
        failed(argv[1], sys.stdin.read(64 * 1024))
    else:
        sys.exit("usage: signal_emit.py new | failed ACCOUNT < ERRORS")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        # The hook goes on to the notifications whatever happens here
        print(f"signal_emit.py: {e}", file=sys.stderr)
