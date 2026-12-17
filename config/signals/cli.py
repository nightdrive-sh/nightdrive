"""Nightdrive's signal bus from a terminal or a script: `nightdrive signals …` (docs/signals.md, Dashboard #3751).
hypr/scripts/signals runs it: a module, so Python keeps it compiled (a script is compiled anew on every run).

  signals emit TOPIC [KEY=VALUE…] [KEY:=JSON…] [--json DATA] [--state] [--key KEY] [--src NAME] [-q] [--or-notify]
        send one signal: data from KEY=VALUE (text) and KEY:=JSON (a number, true, a list) or --json '{…}'.
        --state: a state (the bus keeps its latest value, per --key: which display, sink, VM); --src: who sent it (default cli). Never waits: exit 1 at
        once when the bus isn't running (-q: without saying so). A TOPIC ending in .request asks instead
        (request.py): prints go or cancel, exit 0 on go, 1 on cancel; no bus or no answer in 300 ms is go.
        --json-out: the answer as {answer, why}. --or-notify: with no bus, show the catalogue's notification for it
        here (rules_defaults.fallback, #3776), so a source's notification is never lost
  signals watch [PATTERN…] [--json]
        every signal from now on (mail.*, *.request; all without one): time, topic, data, and a ? for a topic
        missing from the catalogue. --json: each as its JSON line. Waits for the bus when it isn't running
  signals recent [-n N] [PATTERN…] [--json]
        the last N (50) the bus remembers (the last 1000, in memory only). --json: {signals: [oldest … newest]}
  signals state [PATTERN…] [--json]
        each state topic's latest value (power.ac, dnd, place.current). --json: {signals: […]}
        --for-claude (recent, state): only what Access lets Claude read (claude_view.py): a signal whose area's Read
        isn't Allow is left out, and a field whose own area's isn't is taken out (signals_recent, #3755)
  signals list [PATTERN…] [--json]
        the catalogue (catalog.py): every signal Nightdrive sends. --json: {signals: [{name, kind, area, summary,
        data, examples, source, owner}], problems: […]}
  signals held [--json]
        the requests a rule holds now, each waiting for its card's Continue or Cancel (holds.py)
  signals decide ID go|cancel [--json]
        answers a held request as its card would: go (it happens) or cancel
  signals shows TOPIC [--json DATA]
        for a source that shows its own notification (a template's shown_by: Bluetooth, the internet, the battery):
        exit 0 when it should, 1 when its default rule is muted or a rule of the user's replaces it (rules_shown.py)

`-IS` and the emit path's few imports keep a sent signal ≤ 10 ms as a process (signals_perf_test.py); the other
commands import what they like.
"""
import sys, time

import wire  # the launcher put this folder on sys.path

NO_BUS = "signals: the bus isn't running (systemctl --user start nightdrive-signals)"
OR_NOTIFY = False     # emit --or-notify


def fail(text, code=1):
    print(text, file=sys.stderr)
    sys.exit(code)


# --- emit: kept to _socket and string work ---------------------------------------------------------------------------

def emit_args(argv):
    """(topic, data as JSON text, kind, src, quiet, json_out, key) from emit's arguments, parsed by hand: argparse
    would import re and cost the budget."""
    topic, pairs, raw, kind, src, quiet, json_out, key = None, [], None, None, "cli", False, False, None
    global OR_NOTIFY
    it = iter(argv)
    for a in it:
        if a == "--json":
            raw = next(it, None)
            if raw is None:
                fail("signals emit: --json needs the data, '{…}'", 2)
        elif a == "--state":
            kind = "state"
        elif a == "--key":
            key = next(it, None) or fail("signals emit: --key needs a value (DP-1, a sink's name)", 2)
            if len(key) > wire.MAX_KEY:
                fail(f"signals emit: --key: at most {wire.MAX_KEY} characters", 2)
        elif a == "--src":
            src = next(it, None) or fail("signals emit: --src needs a name", 2)
        elif a == "--or-notify":
            OR_NOTIFY = True
        elif a in ("-q", "--quiet"):
            quiet = True
        elif a == "--json-out":
            json_out = True
        elif topic is None:
            topic = a
        elif ":=" in a and a.index(":=") > 0:
            k, v = a.split(":=", 1)
            pairs.append(wire.json_str(k) + ":" + v)
        elif "=" in a and a.index("=") > 0:
            k, v = a.split("=", 1)
            pairs.append(wire.json_str(k) + ":" + wire.json_str(v))
        else:
            fail(f"signals emit: {a!r} isn't KEY=VALUE or KEY:=JSON", 2)
    if topic is None:
        fail("usage: signals emit TOPIC [KEY=VALUE…] [KEY:=JSON…] [--json DATA] [--state] [--key KEY] [--src NAME] [-q]",
             2)
    if not wire.valid_topic(topic):
        fail(f"signals emit: {topic!r}: lower case words joined by dots (user.backup-done), no wildcards", 2)
    data = raw if raw is not None else "{" + ",".join(pairs) + "}"
    if raw is not None or any(":=" in a for a in argv):
        import json      # only now: KEY:=JSON and --json are checked here, as the broker would drop them unseen
        try:
            if not isinstance(json.loads(data), dict):
                fail("signals emit: --json takes an object, '{…}'", 2)
        except ValueError as e:
            fail(f"signals emit: the data isn't JSON: {e}", 2)
    return topic, data, kind, src, quiet, json_out, key


def emit(argv):
    topic, data, kind, src, quiet, json_out, key = emit_args(argv)
    if topic.endswith(".request"):
        if kind == "state":
            fail("signals emit: a request can't be a --state", 2)
        import request
        answer, why = request.ask(topic, data, src, on_held=lambda line: print("held: " + line, file=sys.stderr))
        print(answer if not json_out else '{"answer":%s,"why":%s}' % (wire.json_str(answer), wire.json_str(why)))
        if why != "nothing held it" and not json_out:
            print(f"({why})", file=sys.stderr)
        sys.exit(0 if answer == "go" else 1)
    import _socket
    line = wire.encode(topic, kind or "event", data, src, time.time(), wire.new_id(), key).encode(errors="replace")
    if len(line) > wire.MAX_DATAGRAM:
        fail(f"signals emit: {len(line)} bytes, at most {wire.MAX_DATAGRAM}: a signal is a fact, not a payload", 2)
    s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_DGRAM)
    s.setblocking(False)     # never wait: a full queue drops this one rather than hold up the sender
    try:
        s.sendto(line, wire.emit_path())
        return
    except (FileNotFoundError, ConnectionRefusedError):
        why = NO_BUS
    except BlockingIOError:
        why = "signals: the bus is busy: this one was dropped"
    except OSError as e:
        why = f"signals: {e}"
    finally:
        s.close()
    if OR_NOTIFY:
        import json, rules_defaults
        if rules_defaults.fallback(topic, json.loads(data), src, key) and not quiet:
            print(why + ": its notification shown here", file=sys.stderr)
    sys.exit(1) if quiet else fail(why)


# --- the stream: watch, recent, state ----------------------------------------------------------------------------------

def connect():
    import socket
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(wire.stream_path())
    except (FileNotFoundError, ConnectionRefusedError):
        s.close()
        return None
    except OSError as e:
        fail(f"signals: {e}")
    return s


def ask_once(cmd):
    """One command and its one-line answer, as a dict."""
    import json
    s = connect() or fail(NO_BUS)
    with s, s.makefile("rwb") as f:
        f.write(json.dumps(cmd).encode() + b"\n")
        f.flush()
        s.settimeout(5)
        reply = json.loads(f.readline() or b"{}")
    if not reply.get("ok"):
        fail("signals: " + reply.get("error", "no answer from the bus"))
    return reply


def colour(on):
    return (lambda code, text: f"\033[{code}m{text}\033[0m") if on else (lambda code, text: text)


def show(msg, known, paint):
    """One signal as a line: local time to the millisecond, the topic (? when the catalogue lacks it), its data."""
    import datetime, json
    when = datetime.datetime.fromtimestamp(msg.get("ts", 0)).isoformat(timespec="milliseconds")
    topic = msg.get("t", "?")
    mark = " " if known(topic) else paint("33", "?")
    kind = {"state": paint("36", " [state]"), "request": paint("35", " [request]")}.get(msg.get("kind"), "")
    if msg.get("key"):
        kind = paint("36", f" [{msg['key']}]") + kind
    data = " ".join(f"{k}={v if isinstance(v, str) and v and ' ' not in v else json.dumps(v, ensure_ascii=False)}"
                    for k, v in (msg.get("data") or {}).items())
    src = paint("2", f"  · {msg.get('src', '')}")
    return f"{paint('2', when)} {mark}{paint('1', topic)}{kind}  {data}{src}"


def known_topics():
    import catalog
    entries, _ = catalog.load()
    return catalog.known_matcher(entries)


def patterns_of(pats):
    bad = [p for p in pats if not wire.valid_pattern(p)]
    if bad:
        fail(f"signals: {bad[0]!r}: a topic in which a whole word may be * (mail.*, *.request)", 2)
    return pats or ["*"]


def watch(pats, as_json, recent=0):
    """recent: the last N first, asked on the same connection after the watch, so the bus has it before it answers:
    a signal sent between another `recent` and this watch is in one or the other (Logs, #4805). One that comes
    before the answer is held until it has come, and shown once"""
    import json
    known, paint = known_topics(), colour(sys.stdout.isatty() and not as_json)
    waiting = False

    def out(line):
        if as_json:
            sys.stdout.write(line.decode(errors="replace"))
        else:
            print(show(json.loads(line), known, paint))
        sys.stdout.flush()
    while True:
        s = connect()
        if s is None:
            if not waiting:
                print("signals: waiting for the bus…", file=sys.stderr)
                waiting = True
            time.sleep(1)
            continue
        if waiting:
            print("signals: connected", file=sys.stderr)
        waiting = False
        with s, s.makefile("rwb") as f:
            f.write(json.dumps({"op": "watch", "patterns": pats}).encode() + b"\n")
            if recent:
                f.write(json.dumps({"op": "recent", "n": recent, "patterns": pats}).encode() + b"\n")
            f.flush()
            held = [] if recent else None       # the live ones before recent's answer
            for line in f:
                if held is not None:
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(msg, dict) and "ok" in msg and "topic" not in msg:
                        got = msg.get("signals") or []
                        ids = {m.get("id") for m in got if isinstance(m, dict) and m.get("id")}
                        for m in got:
                            out(json.dumps(m, ensure_ascii=False).encode() + b"\n")
                        for m, raw in held:
                            if not (isinstance(m, dict) and m.get("id") in ids):
                                out(raw)
                        held = None
                    else:
                        held.append((msg, line))
                    continue
                out(line)
            recent = 0      # after the bus came back: from now on only
        print("signals: the bus went away", file=sys.stderr)


def listing(pats, as_json):
    import catalog, json
    entries, problems = catalog.load()
    match = wire.matcher(pats)
    entries = [e for e in entries if match(e["name"].removesuffix(".*")) or e["name"] in pats]
    if as_json:
        print(json.dumps({"signals": entries, "problems": problems}, ensure_ascii=False, indent=2))
        return
    paint = colour(sys.stdout.isatty())
    width = max((len(e["name"]) for e in entries), default=10)
    for e in entries:
        kind = "" if e["kind"] == "event" else f" [{e['kind']}]"
        print(f"{paint('1', e['name'].ljust(width))}  {e['summary']}{paint('2', kind)}")
        if e["data"]:
            print(" " * (width + 2) + paint("2", " ".join(sorted(e["data"]))))
    for p in problems:
        print(f"problem: {p}", file=sys.stderr)


def held(a):
    """signals held / decide: the held requests, and the card's answer from a terminal."""
    import json
    if a.cmd == "held":
        rows = ask_once({"op": "held"})["held"]
        if a.json:
            return print(json.dumps({"held": rows}, ensure_ascii=False, indent=2))
        for h in rows:
            print(f"{h['id']}  {h['topic']}  {h['seconds']} s left: {h['text']}")
        return None if rows else print("Nothing is held.")
    ask_once({"op": "decide", "id": a.id, "answer": a.answer, "by": "command"})
    print(json.dumps({"id": a.id, "answer": a.answer}) if a.json else f"{a.id}: {a.answer}")


def main():
    argv = sys.argv[1:]
    if argv[:1] == ["emit"]:
        # --json is the data here; --json-out is the request's answer as JSON (nightdrive signals emit … --json-out)
        return emit(argv[1:])
    import argparse, json
    ap = argparse.ArgumentParser(prog="nightdrive signals", description="Nightdrive's signal bus (docs/signals.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("emit", help="send a signal: emit TOPIC [KEY=VALUE…]")
    for name, text in (("watch", "every signal from now on"), ("recent", "the last ones the bus remembers"),
                       ("state", "each state topic's latest value"), ("list", "the catalogue")):
        p = sub.add_parser(name, help=text)
        p.add_argument("patterns", nargs="*", metavar="PATTERN")
        p.add_argument("--json", action="store_true")
        if name == "recent":
            p.add_argument("-n", type=int, default=50)
        if name == "watch":
            p.add_argument("--recent", type=int, default=0, metavar="N", help="the last N first, with nothing between")
        if name in ("recent", "state"):
            p.add_argument("--for-claude", action="store_true")
        if name == "recent":
            p.add_argument("--state", action="store_true", help="each state's latest instead (Claude's one tool)")
    sub.add_parser("reload", help="the bus reads its catalogue and the rules again (a plugin's signals.json)")
    p = sub.add_parser("held", help="the requests held now")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("decide", help="answer a held request: decide ID go|cancel")
    p.add_argument("id")
    p.add_argument("answer", choices=("go", "cancel"))
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("shows", help="whether a source shows its own notification for TOPIC (exit 0) or not (1)")
    p.add_argument("topic")
    p.add_argument("--json", dest="data", default="{}", help="the signal's data, for the rules' if")
    a = ap.parse_args(argv)
    if a.cmd == "shows":
        import rules_shown
        try:
            data = json.loads(a.data)
        except ValueError:
            fail("signals shows: --json takes the data as a JSON object", 2)
        sys.exit(0 if rules_shown.shows(a.topic, data if isinstance(data, dict) else {}) else 1)
    if a.cmd == "reload":
        return ask_once({"op": "reload"}) and None
    if a.cmd in ("held", "decide"):
        return held(a)
    pats = patterns_of(a.patterns)
    try:
        if a.cmd == "watch":
            watch(pats, a.json, max(0, a.recent))
        elif a.cmd == "list":
            listing(pats, a.json)
        else:
            op = "state" if getattr(a, "state", False) else a.cmd
            cmd = {"op": op, "patterns": pats, **({"n": a.n} if op == "recent" else {})}
            got = ask_once(cmd)["signals"]
            if getattr(a, "for_claude", False):
                import claude_view
                got = claude_view.View().signals(got)
            if a.json:
                print(json.dumps({"signals": got}, ensure_ascii=False, indent=2))
            else:
                known, paint = known_topics(), colour(sys.stdout.isatty())
                for msg in got:
                    print(show(msg, known, paint))
    except (KeyboardInterrupt, BrokenPipeError):
        sys.exit(130)
