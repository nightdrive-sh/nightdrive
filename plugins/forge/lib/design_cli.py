#!/usr/bin/env python3
"""nightforge design (#4626): templates of the user's own, designed with Claude. The window runs these with --json, and the
Claude it has beside the model runs check, versions and back."""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))          # python3 -I leaves it out

import cli  # noqa: E402
import design  # noqa: E402
import design_chat  # noqa: E402
import templates  # noqa: E402


def new(args):
    asked = sys.stdin.read() if args.asked == ["-"] else " ".join(args.asked)
    name = design.new(asked, args.source)
    cli.out(args, {"id": name, "folder": design.folder(name)}, ["%s  %s" % (name, design.folder(name))])


def check(args):
    cli.engine()            # numpy, or a line that says it isn't there
    import design_check
    r = design_check.check(args.id)
    cli.out(args, r, design_check.said(r))
    if not r["ok"]:
        sys.exit(1)


def versions(args):
    found = design.versions(args.id)
    latest = design.now_version(args.id)            # its name aside: a rename is no other version (#4789)
    cli.out(args, [{"number": n, "file": path, "now": n == latest} for n, path in found],
            ["%d%s  %s" % (n, " (now)" if n == latest else "", path) for n, path in found] or ["none yet"])


def back(args):
    n = design.back(args.id, args.number)
    cli.out(args, {"id": args.id, "version": n}, ["Back to version %d: the user sees it now" % n])


def rename(args):
    was = design.rename(args.id, args.name)
    cli.out(args, {"id": args.id, "name": " ".join(args.name.split()), "was": was}, ["%s is now %s" % (was, args.name)])


def trash(args):
    design.folder(args.id)
    name = next(t["name"] for t in templates.own_templates() if t["id"] == args.id)
    design_chat.stop(args.id)
    cli.out(args, {"id": args.id, "name": name, "trashed": design.trash(args.id)}, ["%s is in the trash" % name])


def parser():
    ap = argparse.ArgumentParser(prog="nightforge design")
    sub = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def command(name, run, text, *words):
        c = sub.add_parser(name, help=text, description=text)
        for w in words:
            c.add_argument(w)
        c.add_argument("--json", action="store_true")
        c.set_defaults(run=run)
        return c
    c = command("new", new, "a folder for a new one, named for what is asked for")
    c.add_argument("asked", nargs="*", help="- reads it from the input")
    c.add_argument("--from", dest="source", metavar="TEMPLATE", help="a copy of this one to begin with")
    command("check", check, "try its draft.scad: the model, its limits, the printer. One that passes is the template", "id")
    command("versions", versions, "what it has been", "id")
    command("back", back, "to the version before this, or to the one with the number", "id").add_argument("number", nargs="?", type=int)
    command("rename", rename, "another name for it", "id", "name")
    command("trash", trash, "to the trash, its conversation stopped", "id")
    sub.add_parser("chat", help="chat ID show|say|stop|permit|new [-- TEXT]: the conversation it is designed in")
    return ap


def main():
    argv = sys.argv[1:]
    try:
        if argv[:1] == ["chat"]:            # its options are tasks chat's, not argparse's
            if argv[1:] == ["-", "can"]:     # whether there is a Claude to design with, whatever the template
                print(json.dumps(design_chat.claude_chat.can("Forge")))
                return
            if argv[1:2] == ["-"] and argv[2:3] and argv[2] in design_chat.claude_chat.PASTES:   # #5528
                try:
                    design_chat.claude_chat.become(design_chat.claude_chat.paste_command("Forge", argv[2], argv[3:]))
                except ValueError as e:
                    raise cli.Stop(str(e))
            if len(argv) < 3:
                raise cli.Stop("chat takes an ID and show, say, stop, permit or new")
            design_chat.run(argv[1], argv[2], argv[3:])
        args = parser().parse_args()
        args.run(args)
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        if not isinstance(e, cli.errors()):
            raise
        sys.exit("nightforge: %s" % e)


if __name__ == "__main__":
    main()
