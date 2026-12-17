"""`today`'s commands that aren't the window (#3287), run by bin/today:
  cli.py show [--json]              the day's review (gather.py): the window's Store reads --json, with the counts,
                                    the invitation's line and the suggestions kept for today
  cli.py suggest [--force] [--json] [-q]   Claude's suggestions for a light day (suggest.py); --force asks again
                                    whatever the day
  cli.py invite                     the morning invitation (invite.py), which the default rule runs
  cli.py settings [--json]          Today's settings; set KEY VALUE … changes them (suggest on|off, few N)
  cli.py set KEY VALUE [KEY VALUE …]  all in one write, as the window's Save does (#4796)
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import gather  # noqa: E402
import settings  # noqa: E402
import suggest  # noqa: E402


def full():
    g = gather.gather()
    g["counts"] = gather.counts(g)
    g["summary"] = gather.summary(g)
    g["light"] = suggest.light(g)
    g["suggestions"] = suggest.read(g["date"])
    g["settings"] = {**settings.read(), "invite": settings.invite_on()}
    return g


def text(g):
    """The review for a terminal: a few lines a part."""
    out = [f"Today, {g['date']}: {g['summary']}"]
    if "events" in g:
        out.append("\nCalendar")
        out += [f"  {'all day' if e['all_day'] else e['start'][11:16]}  {e['title']}" for e in g["events"]] or ["  No events"]
    if "tasks" in g:
        out.append("\nTasks")
        out += [f"  #{t['number']}  {t['title']}" + (f"  (since {t['due_label']})" if t["overdue"] else "")
                for t in g["tasks"]] or ["  Nothing due"]
    if g.get("needs"):
        out.append("\nNeeds you")
        out += [f"  #{t['number']}  {t['title']}  [{t['state']}]" for t in g["needs"]]
    if g.get("quick"):
        out.append("\nQuick tasks")
        out += [f"  {q['title']}  · {q['source']}" for q in g["quick"]]
    if "mail" in g:
        m = g["mail"]
        out.append(f"\nMail: {m['total']} unread")
        out += [f"  {th['authors']}: {th['subject']}" for th in m["threads"]]
    if "inbox" in g:
        out.append(f"\nInbox: {g['inbox']['unread']} unread")
        out += [f"  {x['title']}" for x in g["inbox"]["messages"]]
    if g.get("sessions"):
        out.append("\nSessions")
        out += [f"  {s['name']}  [{s['status']}]" for s in g["sessions"]]
    s = g.get("suggestions") or {}
    if s.get("suggestions"):
        out.append("\nClaude suggests")
        out += [f"  #{x['task']}  {x['title']}: {x['why']}" for x in s["suggestions"]]
    out += [f"\n{k}: {v}" for k, v in g["errors"].items()]
    return "\n".join(out)


def main(argv):
    ap = argparse.ArgumentParser(prog="today")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("show")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("suggest")
    p.add_argument("--force", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("-q", action="store_true")
    sub.add_parser("invite")
    p = sub.add_parser("settings")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("set")
    p.add_argument("pairs", nargs="+", metavar="KEY VALUE")
    a = ap.parse_args(argv)

    if a.cmd == "show":
        g = full()
        print(json.dumps(g, ensure_ascii=False) if a.json else text(g))
    elif a.cmd == "suggest":
        r = suggest.suggest(force=a.force)
        if a.json:
            print(json.dumps(r, ensure_ascii=False))
        elif not a.q:
            if r.get("error"):
                print(r["error"], file=sys.stderr)
            elif r["state"] != "ready":
                print({"off": "Suggestions are off (today set suggest on)",
                       "not-light": "Not a light day: no suggestions (--force asks anyway)"}.get(r["state"], r["state"]))
            for x in r["suggestions"]:
                print(f"#{x['task']}  {x['title']}: {x['why']}")
        return 1 if r["state"] == "failed" else 0
    elif a.cmd == "invite":
        import invite
        d, _ = invite.invite()
        print(d["summary"])
    elif a.cmd == "settings":
        s = settings.read()
        print(json.dumps(s) if a.json else "\n".join(f"{k}: {v}" for k, v in s.items()))
    elif a.cmd == "set":
        if len(a.pairs) % 2:
            ap.error("set KEY VALUE [KEY VALUE …]")
        changes = {}
        for key, value in zip(a.pairs[::2], a.pairs[1::2]):
            if key == "suggest":
                if value not in ("on", "off"):
                    ap.error("suggest on|off")
                changes["suggest"] = value == "on"
            elif key == "few":
                if not value.isdigit():
                    ap.error("few: a number of tasks")
                changes["few"] = int(value)
            else:
                ap.error(f"unknown setting {key!r}: suggest, few")
        print(json.dumps(settings.write(**changes)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
