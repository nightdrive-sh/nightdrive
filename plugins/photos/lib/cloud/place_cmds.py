"""`photos cloud …` for setting it up and for what the window needs: remotes, storage-box, auto, start"""
import argparse
import sys

from . import conf, places, units


def cmd_remotes(_source, _db, _args):
    def show(g):
        print("\n".join(f"{r['name']}:  {r['type']}" for r in g["remotes"]) or (
            "rclone has no remotes: rclone config, or photos cloud storage-box USER" if g["rclone"] else
            "rclone isn't installed: sudo dnf install rclone"))
    return places.listed(), show


def cmd_storage_box(_source, _db, args):
    """The password comes on stdin, so it is in no command line or history"""
    if sys.stdin.isatty():
        import getpass
        password = getpass.getpass("The box's password: ")
    else:
        password = sys.stdin.readline().rstrip("\n")
    return places.storage_box(args.user, password, args.host), lambda g: print(
        f"The box answers, and rclone has it as {g['remote']}. Now: photos cloud setup {g['remote']}Photos")


def cmd_auto(source, _db, args):
    if args.on:
        cloud = conf.either(source.root)["id"]
        conf.choose(source.root, auto=args.on == "on")
        if args.on == "off":
            units.stop(cloud)
    units.follow()
    got = conf.get(source.root)
    on = bool(got) and got.get("auto") is not False
    if conf.reads(source.root):
        return {"auto": on}, lambda g: print(f"New photos in the cloud show here automatically, within {units.every()} minutes" if g["auto"] else
                                             "What is new in the cloud comes only with photos cloud refresh")
    return {"auto": on}, lambda g: print(f"New photos are uploaded automatically, within {units.every()} minutes" if g["auto"] else
                                         "Photos are uploaded only with photos cloud upload")


def cmd_start(source, _db, args):
    units.start(source.root, [args.job, *(["--deleted"] if args.deleted else []), *(["--if-held", args.if_held] if args.if_held is not None else []),
                              *(["--auto"] if args.auto else [])])
    return {"started": args.job}, lambda g: print(f"{g['started']} has begun: photos cloud tells how it goes")


def add(which):
    """which: the subcommands of photos cloud"""
    out = []
    for name, act in (("remotes", cmd_remotes), ("storage-box", cmd_storage_box), ("auto", cmd_auto), ("start", cmd_start)):
        s = which.add_parser(name)
        s.set_defaults(act=act)
        s.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        out.append(s)
    _, box, auto, start = out
    box.add_argument("user")
    box.add_argument("--host", metavar="HOST[:PORT]")
    auto.add_argument("on", nargs="?", choices=("on", "off"))
    start.add_argument("job", choices=("upload", "verify", "rebuild", "refresh"))
    start.add_argument("--deleted", action="store_true")
    start.add_argument("--if-held", metavar="KEY")
    start.add_argument("--auto", action="store_true")       # as the timer's: it waits for Wi-Fi, where one asked for doesn't
