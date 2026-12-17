"""`nightdrive alarm …`: alarms from a terminal, a script or Claude's tool (alarms.py, docs/signals.md › Rules,
Dashboard #3754). hypr/scripts/alarm runs it.

  alarm TEXT [--title TITLE] [--json]   raises one now: the card on the main display, its sound until acknowledged
  alarm list [--json]                   the alarms up, oldest first
  alarm ack ID|all [--json]             acknowledges one, or all: the card goes and the sound stops. --json:
                                        {acked: [...], ids: [...], titles}
  alarm unack ID… [--json]              the undo of an ack (Claude's alarm_ack): up again as they were

--for-claude (list, ack): without the text filled from a signal Access doesn't let Claude read (claude_view.py).
With no bus running, `alarm TEXT` shows a critical notification instead (exit 1), so the alarm isn't lost.
"""
import argparse, datetime, json, os, subprocess, sys

import actions
import cli


def show(a):
    at = datetime.datetime.fromtimestamp(a["at"]).strftime("%H:%M")
    by = f"  (rule {a['rule']})" if a.get("rule") else ""
    return f"{a['id']}  {at}  {a['title']}" + (f": {a['text']}" if a["text"] else "") + by


def seen(a, rows):
    if not a.for_claude:
        return rows
    import claude_view
    return claude_view.View().alarms(rows)


def main():
    argv = sys.argv[1:]
    if argv[:1] not in (["list"], ["ack"], ["unack"], ["-h"], ["--help"]):
        argv = ["raise"] + argv
    ap = argparse.ArgumentParser(prog="nightdrive alarm", description="Alarms (docs/signals.md › Rules)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("raise", help="alarm TEXT: raise one now")
    p.add_argument("text")
    p.add_argument("--title")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("list", help="the alarms up")
    p.add_argument("--json", action="store_true")
    p.add_argument("--for-claude", action="store_true")
    p = sub.add_parser("ack", help="acknowledge one, or all")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p.add_argument("--for-claude", action="store_true")
    p = sub.add_parser("unack", help="up again, as they were")
    p.add_argument("ids", nargs="+")
    p.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "raise":
        s = cli.connect()
        if s is None:
            subprocess.run(actions.notify_argv(a.title or "Alarm", a.text, "lucide:siren", "critical", pinned=True),
                           capture_output=True)
            cli.fail(cli.NO_BUS + ": shown as a notification instead")
        s.close()
        got = cli.ask_once({"op": "alarm", "title": a.title, "text": a.text})["alarm"]
        print(json.dumps(got, ensure_ascii=False) if a.json else got["id"])
    elif a.cmd == "list":
        up = seen(a, cli.ask_once({"op": "alarms"})["alarms"])
        if a.json:
            print(json.dumps({"alarms": up}, ensure_ascii=False, indent=2))
        else:
            print("\n".join(show(x) for x in up) or "No alarms.")
    elif a.cmd == "unack":
        back = cli.ask_once({"op": "unack", "ids": a.ids})["alarms"]
        print(json.dumps({"alarms": back}, ensure_ascii=False) if a.json else
              "\n".join(f"Up again: {x['id']}: {x['title']}" for x in back))
    else:
        by = "claude" if os.environ.get("NIGHTDRIVE_MCP") == "1" else "command"
        gone = seen(a, cli.ask_once({"op": "ack", "id": a.id, "by": by})["acked"])
        print(json.dumps({"acked": gone, "ids": [x["id"] for x in gone],
                          "titles": ", ".join(x["title"] for x in gone)}, ensure_ascii=False) if a.json else
              "\n".join(f"Acknowledged {x['id']}: {x['title']}" for x in gone))


if __name__ == "__main__":
    main()
