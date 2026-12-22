#!/usr/bin/python3 -I
"""A schedule or remind row's time came (Dashboard #3762): its systemd timer runs `timer_fire.py APP ID`.

It sends timer.fired {rule} to the bus, whose rule for that row does the rest (rules_rows.py). A timer must fire with
the bus down too, so this waits up to TAKE_WAIT for the bus's runner to take the row (claimed, or marked to wait for
the unlock); when nothing took it, or there was no bus to send to, it runs the rule itself, in this timer's service,
with the same runner (actions.run_job). The row's claim keeps the two from both acting when the bus was only slow.

  timer_fire.py APP ID [--json]     APP remind or schedule; --json: {rule, sent, by: bus | here | nobody}
"""
import json, os, socket, sys, time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import rules_rows  # noqa: E402
import wire  # noqa: E402

TAKE_WAIT = 10.0         # s for the bus's runner to take the row before this runs it itself
POLL = 0.25


def send(rule_id):
    """timer.fired to the bus's datagram socket → True when it took the datagram (the bus runs)."""
    line = wire.encode("timer.fired", "event", json.dumps({"rule": rule_id}), "timers", time.time(), wire.new_id())
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(line.encode(errors="replace"), wire.emit_path())
        return True
    except OSError:
        return False
    finally:
        s.close()


def taken(app, rid, p=None):
    """The bus's runner has it: gone from the file (claimed, or cancelled), or marked to wait for the unlock, or while
    it asks the Hub (remind_hub.settle)."""
    r = rules_rows.find(app, rid, p)
    return r is None or r["row"].get("state") == "unlock" or bool(r["row"].get("late"))


def fire(app, rid, p=None, sender=send, wait=TAKE_WAIT, run=None):
    """→ {rule, sent, by}: by bus (its runner took it), here (run here: no bus, or it took nothing), nobody (no such
    row: it ran already, or was cancelled)."""
    rule = rules_rows.find(app, rid, p)
    if rule is None:
        return {"rule": rules_rows.rule_id(app, rid), "sent": False, "by": "nobody"}
    sent = sender(rule["id"])
    end = time.monotonic() + wait
    while sent:
        if taken(app, rid, p):
            return {"rule": rule["id"], "sent": True, "by": "bus"}
        if time.monotonic() >= end:
            break
        time.sleep(POLL)
    if run is None:
        import actions
        run = actions.run_job
    msg = {"t": "timer.fired", "kind": "event", "src": "timers", "ts": time.time(), "data": {"rule": rule["id"]}}
    run(rule, msg, "fired")
    return {"rule": rule["id"], "sent": sent, "by": "here"}


def main(argv):
    args = [a for a in argv if a != "--json"]
    if len(args) != 2 or args[0] not in rules_rows.APPS:
        sys.exit("usage: timer_fire.py remind|schedule ID [--json]")
    out = fire(*args)
    print(json.dumps(out) if "--json" in argv else f"{out['rule']}: {out['by']}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
