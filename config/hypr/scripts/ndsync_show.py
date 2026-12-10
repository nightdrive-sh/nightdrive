"""What `nightdrive sync` says (ndsync.py, #3359): its questions on a conflict, its report, and `sync status`.

A conflict is asked only in a terminal (stdin a tty, not --json): a launcher row or a script gets the list and exit 3,
and the person picks in a terminal or with --keep. Each conflict is asked once per run, also when the merge is made
again after a file changed meanwhile.
"""
import json
import sys

import ndsync_merge as merge
import ndsync_programs

CONFLICT = 3


def diff(r, old, new):
    """Lines of what changed from commit old to new, key by key."""
    if not new or old == new:
        return []
    of, nf = r.files(old), r.files(new)
    out = []
    for p in sorted(set(of) | set(nf)):
        if of.get(p) != nf.get(p) and p == "programs.json":     # a program added or removed, by its name
            out += ndsync_programs.changes(r.blob(of.get(p)), r.blob(nf.get(p)))
        elif of.get(p) != nf.get(p) and p.endswith(".json"):
            out += merge.changes(p, r.blob(of.get(p)), r.blob(nf.get(p)))
    return out


def asker(a, me):
    """pick(conflict, machine, here): "here", "there" or None (stop). here: the machine whose value is "here", this one
    but in a join, where two others disagree."""
    asked = {}
    tty = sys.stdin.isatty() and not a.json

    def pick(c, machine, here):
        if a.keep:
            return a.keep
        if not tty:
            return None
        key = (machine, c.file, c.key, merge.show(c.here), merge.show(c.there))
        if key not in asked:
            if here.split(" + ")[0] == me:
                print("\n%s was changed here and on %s:" % (c.name(), machine))
                print("  1  here (%s): %s" % (here, merge.show(c.here)))
            else:
                print("\n%s differs on %s and %s:" % (c.name(), here, machine))
                print("  1  %s: %s" % (here, merge.show(c.here)))
            print("  2  %s: %s" % (machine, merge.show(c.there)))
            answer = None
            while answer is None:
                try:
                    got = input("Keep which? [1/2, Enter stops the sync] ").strip().lower()
                except EOFError:
                    got = ""
                answer = {"1": "here", "2": "there", "": False}.get(got)
            asked[key] = answer or None
        return asked[key]
    return pick


def lines(title, items, out):
    if items:
        out.append(title)
        out += ["  " + i for i in items]


def report(a, st, joined=False):
    if a.json:
        print(json.dumps(st, indent=1, ensure_ascii=False))
        return CONFLICT if st["state"] == "conflict" else 1 if st["state"] == "error" else 0
    out = []
    for w in st.get("warnings") or []:
        out.append(w + ".")
    if st["state"] == "conflict":
        out.append("Stopped: the same setting changed here and on another machine. Nothing was written here.")
        for c in st["conflicts"]:
            mine = c["here_machine"].split(" + ")[0] == st["machine"]
            mark = "here (%s)" % c["here_machine"] if mine else c["here_machine"]
            out.append("  %s\n    %s: %s\n    %s: %s" % (c["name"], mark, c["here"], c["machine"], c["there"]))
        out.append("Pick in a terminal (nightdrive sync), or keep one side for all: nightdrive sync --keep here|there")
        print("\n".join(out))
        return CONFLICT
    if st["state"] == "error":
        print("\n".join(out + [st["error"]]), file=sys.stderr)
        return 1
    if st["state"] == "dry_run":
        lines("Changed here since the last sync (would be sent):", st.get("here"), out)
        lines("Would change here:", st.get("would_change"), out)
        if not st.get("here") and not st.get("would_change"):
            out.append("Nothing to sync: the settings are the same here as on the machines fetched.")
        print("\n".join(out))
        return 0
    lines("Sent from here:" if st.get("sent") else "Changed here (waits to be sent):", st.get("here"), out)
    lines("Changed here from the other machines:", st.get("would_change"), out)
    if joined:
        out.append("Joined as %s. %s" % (st["machine"], "The settings are the other machines' now; this machine's own "
                                         "stay in the history." if st.get("machines") else
                                         "The first machine: its settings are the ones the others take."))
    elif not st.get("here") and not st.get("would_change"):
        out.append("Up to date.")
    if st.get("sent"):
        out.append("This machine's settings are on the Hub.")
    print("\n".join(out))
    return 0


def status(a, st):
    if a.json:
        print(json.dumps(st, indent=1, ensure_ascii=False))
        return 0
    if not st.get("joined"):
        print("This machine doesn't sync its settings: nightdrive sync join")
        return 0
    out = ["%s, last synced %s." % (st["machine"], st.get("last_ok") or "never")]
    if st.get("state") == "conflict":
        out.append("The last sync stopped on a conflict: run nightdrive sync in a terminal.")
    elif st.get("state") == "error":
        out.append("The last sync failed: %s" % st.get("error"))
    missing = (st.get("programs") or {}).get("missing") or []
    if missing:
        out.append("%d program%s from the other machines to install here: nightdrive sync programs install"
                   % (len(missing), "" if len(missing) == 1 else "s"))
    gone = [r["name"] for r in (st.get("programs") or {}).get("removed_here") or [] if isinstance(r, dict)]
    if gone:
        out.append("Removed on another machine, still installed here: %s" % ", ".join(gone))
    lines("Changed here since:", st.get("here"), out)
    for m, items in sorted((st.get("elsewhere") or {}).items()):
        lines("Changed on %s (as last fetched):" % m, items, out)
    if not st.get("here") and not any((st.get("elsewhere") or {}).values()):
        out.append("Nothing changed here or in what was last fetched (nightdrive sync --dry-run fetches).")
    print("\n".join(out))
    return 0
