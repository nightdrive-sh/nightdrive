#!/usr/bin/python3 -I
"""nightdrive printers: the printers on this network, their jobs, and printing (docs/printing.md, Dashboard #3683).
Settings › Printers, the top bar, Files' Print and Claude's printing tools use it too.

  printers [list] [--json]           the printers here now: [{name, dnssd_name, uuid, model, info, uri, state
                                     (idle|printing|stopped|unreachable), accepting, reasons: [{reason, severity,
                                     text}], message, supplies: [{name, type, color, level, low}], duplex, color,
                                     default}]
  printers jobs [--completed] [--json]
                                     the jobs waiting or printing (--completed: done, canceled or aborted):
                                     [{id, printer, title, user, state, reasons, created, completed, pages}]
  printers cancel ID|--all [--printer NAME] [--json]
                                     cancels a job, or all waiting ones (of one printer): {canceled: [ids]}
  printers print FILE [--printer NAME] [--copies N] [--duplex [long|short|off]] [--pages 1-3,5] [--json]
                                     PDFs, images and text as they are, Office documents through LibreOffice:
                                     {job, printer, file, converted}
  printers default [NAME] [--json]   the default printer, or makes NAME it and remembers it for this Wi-Fi
                                     (choose.py): {default, network}
  printers testpage [NAME] [--json]  CUPS's test page: {job, printer}
  printers serve                     nightdrive-printers.service: the default by network (service.py)

NAME is a queue name as list gives it, the name print dialogs show (its mDNS name) or its UUID, in any case; without
--printer, the default. Errors go to stderr with exit 1 ({"error": …} on stdout too with --json).
`printers --wire …` takes the arguments with "%25" a "%" and "%XX" a byte that isn't UTF-8: Files' Print sends a
Latin-1 name so, as Qt drops that byte from argv (#4895).
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import cups  # noqa: E402  reading CUPS (cups.py)
import send  # noqa: E402  printing and changing (send.py)
from cups import CupsError  # noqa: E402


def parser():
    p = argparse.ArgumentParser(prog="nightdrive printers", description="The printers on this network and printing.")
    p.add_argument("--json", action="store_true", help="JSON for scripts and tools")
    sub = p.add_subparsers(dest="cmd")
    js = argparse.ArgumentParser(add_help=False)  # --json after the subcommand too
    js.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    sub.add_parser("list", parents=[js], help="the printers here now")
    s = sub.add_parser("jobs", parents=[js], help="jobs waiting or printing")
    s.add_argument("--completed", action="store_true", help="done, canceled or aborted ones instead")
    s = sub.add_parser("cancel", parents=[js], help="cancel a job, or --all")
    s.add_argument("job", nargs="?")
    s.add_argument("--all", action="store_true")
    s.add_argument("--printer")
    s = sub.add_parser("print", parents=[js], help="print a file")
    s.add_argument("file")
    s.add_argument("--printer")
    s.add_argument("--copies", type=int, default=1)
    s.add_argument("--duplex", nargs="?", const="long", choices=sorted(send.SIDES))
    s.add_argument("--pages")
    s = sub.add_parser("default", parents=[js], help="the default printer, or set it")
    s.add_argument("name", nargs="?")
    s = sub.add_parser("testpage", parents=[js], help="print CUPS's test page")
    s.add_argument("name", nargs="?")
    sub.add_parser("serve")  # nightdrive-printers.service (service.py), not for people
    return p


def label(p):
    """A printer as a person knows it: the name it announces (print dialogs show it), else the queue's."""
    return p["dnssd_name"] or p["info"] or p["name"]


def show_printers(printers):
    if not printers:
        print("No printers on this network. A printer that prints without a driver (IPP Everywhere, AirPrint) shows "
              "here once it is on and on the same network.")
        return
    for p in printers:
        state = p["state"] + "".join(f" · {r['text']}" for r in p["reasons"])
        print(f"{'* ' if p['default'] else '  '}{label(p)}  ({state})")
        about = [p["name"]]
        if p["model"]:
            about.append(p["model"])
        if p["duplex"] is not None:
            about.append("two-sided" if p["duplex"] else "one-sided")
        if p["color"] is not None:
            about.append("colour" if p["color"] else "black and white")
        about += [f"{s['name']} {s['level']} %" for s in p["supplies"] if s["level"] is not None]
        print("    " + " · ".join(about))
    if any(p["default"] for p in printers):
        print("\n* the default printer")


def show_jobs(jobs):
    if not jobs:
        print("No jobs.")
    for j in jobs:
        when = time.strftime("%H:%M", time.localtime(j["created"])) if j["created"] else ""
        print(f"{j['id']:>5}  {j['state']:<9} {when:>5}  {j['printer'] or '?'}  {j['title'] or ''}")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--wire"]:
        from urllib.parse import unquote_to_bytes
        argv = [os.fsdecode(unquote_to_bytes(a)) for a in argv[1:]]
    args = parser().parse_args(argv)
    cmd = args.cmd or "list"
    if cmd == "serve":
        import service  # GLib and D-Bus only here, so the other commands run without them
        return service.main()
    try:
        if cmd == "list":
            out = cups.printers()
        elif cmd == "jobs":
            out = cups.jobs("completed" if args.completed else "not-completed")
        elif cmd == "cancel":
            if bool(args.job) == args.all:
                raise CupsError("cancel: give a job's number, or --all")
            out = send.cancel(args.job, args.all, args.printer)
        elif cmd == "print":
            out = send.print_file(args.file, args.printer, args.copies, args.duplex, args.pages)
        elif cmd == "default":
            out = send.set_default(args.name) if args.name else {"default": cups.default_name()}
        else:  # testpage
            out = send.testpage(args.name)
    except CupsError as e:
        if args.json:
            print(json.dumps({"error": str(e)}))
        print(f"nightdrive printers: {e}", file=sys.stderr)
        return 1
    if args.json:
        # ASCII: a file name that isn't UTF-8 (print's "file") is \\udcXX, which a UTF-8 stdout can't write (#4895)
        print(json.dumps(out, indent=1))
    elif cmd == "list":
        show_printers(out)
    elif cmd == "jobs":
        show_jobs(out)
    elif cmd == "cancel":
        print(f"Canceled {', '.join(map(str, out['canceled']))}." if out["canceled"] else "No jobs to cancel.")
    elif cmd in ("print", "testpage"):
        print(f"Job {out['job']} on {out['printer']}" + (f" (made a {'PNG' if send.kind(out['file']) == 'image' else 'PDF with LibreOffice'} first)"
                                                          if out.get("converted") else ""))
    elif out.get("network"):
        print(f"{out['default']}, remembered for {out['network']}")
    else:
        print(out["default"] or "No default printer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
