"""The signal bus as a source of Logs (entry.py): `signals recent --json` ({signals: [oldest … newest]}) and
`signals watch --json`'s lines → entries. A source is signals, or signals:PATTERN (mail.*, as `signals watch` takes it).
rule.fired names the signal that fired it (data.signal, its id): its row gets "parent" with that id, so the window
shows it under that signal. Only read here, and kept only in memory: Logs writes no signal anywhere (history.py's rule).
"""
import json
import os
import re

import entry

# The repo's signals command (config/hypr/scripts/signals), from plugins/logs/lib
SIGNALS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..", "config", "hypr", "scripts",
                       "signals")
ERROR_TOPIC = re.compile(r"(^|\.)(failed|error|crash(ed)?)(\.|$)")
WARNING_TOPIC = re.compile(r"(^|\.)(warning|low|held|blocked)(\.|$)")


def patterns(source):
    """signals:mail.*,ha.* → ["mail.*", "ha.*"]; plain signals → [] (every one)"""
    rest = source.split(":", 1)[1] if ":" in source else ""
    return [p for p in rest.split(",") if p]


def level_of(topic, kind):
    if ERROR_TOPIC.search(topic):
        return "error"
    if WARNING_TOPIC.search(topic):
        return "warning"
    return "notice" if kind == "request" else "info"


def summary(data):
    """data as signals watch shows it: key=value, quoted where a value isn't one plain word"""
    return " ".join(f"{k}={v if isinstance(v, str) and v and ' ' not in v else json.dumps(v, ensure_ascii=False)}"
                    for k, v in data.items())


def to_entry(msg, source="signals"):
    topic, data = str(msg.get("t", "?")), msg.get("data") or {}
    if not isinstance(data, dict):
        data = {"value": data}
    ts = msg.get("ts")
    ts = float(ts) if isinstance(ts, (int, float)) else None
    meta = {k: msg[k] for k in ("id", "kind", "src", "key") if msg.get(k) not in (None, "")}
    meta["data"] = data
    if topic == "rule.fired":
        meta["parent"] = data.get("signal") or None
        name = data.get("label") or data.get("rule") or "?"
        message = f"rule {name} fired by {data.get('topic') or '?'}"
        if data.get("wait"):
            message += " (after its wait)"
    else:
        message = summary(data)
    return entry.make(source, message, ts=ts, level=level_of(topic, msg.get("kind")), topic=topic, data=meta)


def from_recent(text, source="signals"):
    """signals recent --json's output → entries, oldest first"""
    try:
        got = json.loads(text or "{}")
    except ValueError:
        return []
    return [to_entry(m, source) for m in got.get("signals", []) if isinstance(m, dict)]


class Parser:
    """signals watch --json's lines → entries, skipping the ones recent already gave (by id)"""

    def __init__(self, source, seen=()):
        self.source, self.seen = source, set(seen)

    def push(self, line):
        line = line.strip()
        if not line:
            return []
        try:
            msg = json.loads(line)
        except ValueError:
            return []
        if not isinstance(msg, dict) or (msg.get("id") and msg["id"] in self.seen):
            return []
        return [to_entry(msg, self.source)]

    def flush(self):
        return []


def recent_argv(source, n=200):
    return [SIGNALS, "recent", "-n", str(n), *patterns(source), "--json"]


def watch_argv(source, recent=0):
    """recent: the last N first, on the watch's own connection (signals watch --recent): one sent after an earlier
    recent call is in them, and the Parser drops what that call gave (#4805)"""
    return [SIGNALS, "watch", *patterns(source), "--json", *(["--recent", str(recent)] if recent else [])]
