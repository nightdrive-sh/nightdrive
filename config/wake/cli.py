#!/usr/bin/python3
"""nightdrive wake: starts another computer over the network with Wake-on-LAN, at home or away (#4826, docs/commands.md
› Network). Claude's wake tools use it too (config/mcp/tools/wake.json).

  wake learn NAME [--via HOST] [--iface IF] [--json]
                     while NAME is on: reads over ssh its wired card, MAC and network, says how to turn wake-on-lan on
                     if it is off, and checks that HOST (always on, on NAME's network, with python3) can reach it.
                     Learning again updates it; a helper learned before is kept and checked again.
                     --json: {name, machine: {…}, wol, fix, via, via_error}
  wake NAME [--via HOST] [--no-wait] [--timeout S] [--force] [--json]
                     sends the magic packet: from here on NAME's network, else through the helper over ssh; then
                     waits until NAME's ssh answers. --json: {name, route: direct|via|none, via, sent, already, awake,
                     seconds}. Exit 0 awake (or sent with --no-wait), 2 no answer in time, 1 an error.
  wake list [--json] the learned machines: {machines: [{name, mac, iface, ip, broadcast, via, learned, home}]}
  wake forget NAME [--json]

NAME is the one ssh reaches it by. Errors go to stderr with exit 1 ({"error": …} on stdout too with --json).
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import learn  # noqa: E402
import packet  # noqa: E402
import remote  # noqa: E402
import route  # noqa: E402
import store  # noqa: E402
from store import WakeError  # noqa: E402

WAIT = 120   # s: a cold start took 42 s to answer (#4826), a slow BIOS or disk check more


def out(data, as_json, text):
    print(json.dumps(data, ensure_ascii=False) if as_json else text, flush=True)


def say(as_json, text):
    """A line of progress, only for a person: --json answers once, at the end."""
    if not as_json:
        print(text, flush=True)


def view(name, m):
    return {"name": name, "mac": m["mac"], "iface": m.get("iface", ""), "ip": m.get("ip", ""),
            "broadcast": m.get("broadcast", ""), "via": m.get("via", ""), "learned": m.get("learned", "")}


def cmd_learn(a):
    name = store.check_name(a.name)
    via = store.check_name(a.via, "The helper's name") if a.via else None
    found = store.get(name)
    if found:
        name, old = found
        via = via or old.get("via") or None
    say(a.json, f"Reading {name}'s network over ssh…")
    facts = learn.read(name, a.iface)
    via_error = learn.check_helper(via, facts) if via else None
    machine = dict(facts, learned=time.strftime("%Y-%m-%d"))
    if via and not via_error:
        machine["via"] = via
    with store.editing() as machines:
        for n in [n for n in machines if n.casefold() == name.casefold()]:
            del machines[n]
        machines[name] = machine
    wol = learn.wol_on(facts)
    fix = "" if wol else learn.fix_command(facts)
    lines = [f"{name}: {facts['iface']} {facts['mac']}, {facts['ip']}/{facts['prefix']} "
             f"(broadcast {facts['broadcast']})"]
    if wol:
        lines.append("Wake-on-LAN is on (magic packet).")
    else:
        lines.append(f"Wake-on-LAN is {facts['wol'] or 'not known'} there. Turn it on there with:\n  {fix}\n"
                     "and in its firmware (BIOS/UEFI) too.")
    if via and via_error:
        lines.append(f"Helper {via}: {via_error}. Learned without it.")
    elif via:
        lines.append(f"Helper {via} sees it: wake works away from home through it.")
    else:
        lines.append(f"No helper: wake works only from {name}'s own network (--via HOST for away).")
    out({"name": name, "machine": view(name, machine), "wol": wol, "fix": fix, "via": machine.get("via", ""),
         "via_error": via_error or ""}, a.json, "\n".join(lines))
    return 1 if via_error else 0


def cmd_wake(a):
    found = store.get(store.check_name(a.name))
    if not found:
        raise WakeError(f"{a.name} isn't learned yet: run `nightdrive wake learn {a.name}` while it is on")
    name, m = found
    via = store.check_name(a.via, "The helper's name") if a.via else m.get("via", "")
    host, port = remote.target(name)
    home = route.is_home(m)
    targets = [(host, port)] + ([(m["ip"], port)] if home and m.get("ip") and m["ip"] != host else [])
    result = {"name": name, "route": "none", "via": "", "sent": False, "already": False, "awake": False,
              "seconds": None}
    if not a.force and route.answers(targets):
        out(dict(result, already=True, awake=True, seconds=0), a.json, f"{name} is already awake")
        return 0
    if home and not a.via:
        try:
            packet.send(m["mac"], m["broadcast"])
        except OSError as e:
            raise WakeError(f"Couldn't send on this network: {e.strerror or e}") from None
        result.update(route="direct", sent=True)
        say(a.json, f"Sent the wake packet to {name} ({m['mac']}) on this network")
    elif via:
        remote.run(via, packet.helper_command(m["mac"], m["broadcast"]), what="python3")
        result.update(route="via", via=via, sent=True)
        say(a.json, f"Sent the wake packet to {name} ({m['mac']}) through {via}")
    else:
        raise WakeError(f"Not on {name}'s network, and it has no helper: learn one with "
                        f"`nightdrive wake learn {name} --via HOST` (a computer always on there)")
    if a.no_wait:
        out(result, a.json, f"Not waiting for {name} to answer")
        return 0
    say(a.json, f"Waiting for {name} to answer (at most {a.timeout} s)…")
    secs = route.wait(targets, a.timeout)
    if secs is None:
        out(result, a.json, f"{name} didn't answer in {a.timeout} s: it may still be starting, or Wake-on-LAN is off "
                            "in its firmware or for its card (`nightdrive wake learn` says)")
        return 2
    out(dict(result, awake=True, seconds=secs), a.json, f"{name} is awake after {secs} s")
    return 0


def cmd_list(a):
    rows = [dict(view(n, m), home=route.is_home(m)) for n, m in sorted(store.load().items())]
    def line(r):
        cols = [r["name"], r["mac"], r["ip"], "via " + r["via"] if r["via"] else "no helper"]
        return "\t".join(cols + (["(this network)"] if r["home"] else []))
    text = "\n".join(line(r) for r in rows) or "No machines yet: nightdrive wake learn NAME (while it is on)"
    out({"machines": rows}, a.json, text)
    return 0


def cmd_forget(a):
    name = store.check_name(a.name)
    with store.editing() as machines:
        gone = [n for n in machines if n.casefold() == name.casefold()]
        if not gone:
            raise WakeError(f"{name} isn't learned")
        del machines[gone[0]]
    out({"name": gone[0], "forgotten": True}, a.json, f"Forgot {gone[0]}")
    return 0


def parser(sub):
    p = argparse.ArgumentParser(prog="nightdrive wake", add_help=True)
    p.add_argument("--json", action="store_true")
    if sub == "learn":
        p.add_argument("name")
        p.add_argument("--via", metavar="HOST")
        p.add_argument("--iface", metavar="IF")
    elif sub in ("forget",):
        p.add_argument("name")
    elif sub is None:
        p.add_argument("name")
        p.add_argument("--via", metavar="HOST")
        p.add_argument("--no-wait", action="store_true")
        p.add_argument("--timeout", type=int, default=WAIT, metavar="S")
        p.add_argument("--force", action="store_true", help="send even when it answers already")
    return p


def main(argv):
    sub = argv[0] if argv and argv[0] in store.RESERVED else None
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__.split("\n\n", 1)[1].rstrip())
        return 0 if argv else 1
    a = parser(sub).parse_args(argv[1:] if sub else argv)
    try:
        return {"learn": cmd_learn, "list": cmd_list, "forget": cmd_forget, None: cmd_wake}[sub](a)
    except (WakeError, packet.PacketError, remote.RemoteError) as e:
        print(e, file=sys.stderr)
        if a.json:
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
