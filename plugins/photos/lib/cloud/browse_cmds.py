"""`photos cloud …` on a computer that only looks at the cloud (browse.py): refresh and leave, and how it stands"""
import argparse
import sys

from . import browse, conf, ended, units


def cmd_refresh(source, db, args):
    def show(g):
        if g.get("none"):
            print(f"{conf.looks(source.root).get('host') or 'The computer that writes'} hasn't uploaded the list of its photos yet: "
                  "it does so at the end of its next upload", file=sys.stderr)
        else:
            print(f"{g['photos']} photos in the cloud, {g['pictures']} small pictures came")
    cloud = conf.looks(source.root)["id"]
    told = (lambda text: print(f"  {text}", file=sys.stderr)) if sys.stderr.isatty() and not args.json else None
    with ended.noted(cloud, "refresh"):
        got = browse.refresh(source, db, told)
    ended.note(cloud, "refresh", None)
    return got, show


def cmd_leave(source, db, _args):
    browse.leave(source, db)
    units.follow()
    return {"remote": None}, lambda _: print("This computer doesn't look at the cloud any more. Nothing in it has changed.")


def limit(source, args):
    """photos cloud free here: only how much room the opened originals may take"""
    if args.on or not args.limit:
        conf.need(source.root)
    browse.limit(source, args.limit)
    return {"limit": args.limit}


def show(s, size, when):
    print(f"{'Cloud':<14}{s['remote']}{'  (at work now)' if s['running'] else ''}")
    print(f"{'Written by':<14}{s['writer'] or 'another computer'}; this computer only looks at it")
    for name, n in (("In the cloud", s["cloud"]), ("Opened here", s["cached"])):
        print(f"{name:<14}{n['count']:>8}  {size(n['bytes'])}")
    if s["none"]:
        print("The list of the photos hasn't been read yet: photos cloud refresh", file=sys.stderr)
    if s["pictures"]:
        print(f"{'No picture yet':<14}{s['pictures']:>8}")
    print(f"Opened originals stay here up to {size(s['limit'])}")
    print(f"Looked at {when(s['read'])}, the list is from {when(s['made'])}")
    if s["covered"]:
        print(f"photos: {len(s['covered'])} aren't on the timeline, as this computer has another photo of the same name: "
              f"{', '.join(s['covered'][:3])}{' …' if len(s['covered']) > 3 else ''}", file=sys.stderr)
    if s["ended"]:
        print(f"photos: the last look at the cloud stopped: {s['ended']['text']}", file=sys.stderr)


def add(which):
    for name, act in (("refresh", cmd_refresh), ("leave", cmd_leave)):
        s = which.add_parser(name)
        s.set_defaults(act=act)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS)


