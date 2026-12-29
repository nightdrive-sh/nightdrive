"""What `nightdrive sync` says (ndsync.py, #3359): its questions on a conflict, its report, and `sync status`.

A conflict is asked only in a terminal (stdin a tty, not --json): a launcher row or a script gets the list and exit 3,
and the person picks in a terminal or with --keep. Each conflict is asked once per run, also when the merge is made
again after a file changed meanwhile.
"""
import json
import sys
import textwrap

import ndsettings
import ndsync_merge as merge
import ndsync_programs

CONFLICT = 3
# The status's lists of what a sync sent and got
CHANGES = ("here", "would_change", "kept_own", "others_own")

# The areas still in their old place, each by its name in docs/sync.md's table (What syncs), which a join says it didn't
# bring (#6184): one that moves into the settings folder goes from here (ndsync_areas_test.py compares the two)
NOT_YET = ("Browser", "Locations", "Machines to wake", "Text from a screenshot", "Translate", "Files",
           "Companion's buttons", "Claude's access", "Claude writes", "Claude in the bar", "Bottom bar", "Mail",
           "Contacts", "Calendar", "Recorder", "Deck")


def not_yet_lines():
    return textwrap.wrap("Not synced yet, so set these on this machine yourself: %s." % ", ".join(NOT_YET), 100,
                         subsequent_indent="  ")


def diff(r, old, new, dropped=()):
    """Lines of what changed from commit old to new, key by key, but for dropped's (noting()): new's value there was
    given up for another machine's."""
    if not new or old == new:
        return []
    of, nf = r.files(old), r.files(new)
    out = []
    for p in sorted(set(of) | set(nf)):
        if of.get(p) != nf.get(p):
            a, b = r.blob(of.get(p)), r.blob(nf.get(p))
            for key in (k for f, k in dropped if f == p):
                b = merge.put_back(a, b, key)
            out += file_diff(p, a, b)
    return out


def file_diff(p, old, new):
    if p == "programs.json":     # a program added or removed, by its name
        return ndsync_programs.changes(old, new)
    return merge.changes(p, old, new) if p != ".gitignore" else []


def machine_of(p):
    """The machine whose own values a path holds, or None."""
    parts = p.split("/")
    return parts[1] if len(parts) == 3 and parts[0] == "machines" else None


def _own_keys(p):
    """The keys of a shared file that this machine has its own values of, which win here."""
    if "/" in p or not p.endswith(".json"):
        return set()
    try:
        return set(ndsettings._load(ndsettings.here_path(p[:-len(".json")])))
    except ndsettings.SettingsError:
        return set()


def incoming(r, old, new, me):
    """What others changed from commit old to new, apart by what it does on this machine (#5018): {"used": lines that
    change this machine, "kept": shared settings this machine has its own value of, "own": [(machine, line)] other
    machines' own values}. Either may be a tree (a join's old)."""
    out = {"used": [], "kept": [], "own": []}
    of, nf = r.files(old), r.files(new)
    for p in sorted(set(of) | set(nf)):
        if of.get(p) == nf.get(p):
            continue
        a, b = r.blob(of.get(p)), r.blob(nf.get(p))
        machine = machine_of(p)
        if machine and machine != me:
            out["own"] += [(machine, x) for x in merge.changes(p.split("/")[2], a, b)]
            continue        # merge's: a program it skips is a null there, not one added
        keys = _own_keys(p)
        o, n = ({} if x is None else merge._json(x) for x in (a, b))
        if not keys or not isinstance(o, dict) or not isinstance(n, dict):
            out["used"] += file_diff(p, a, b)
            continue
        for name, mine in (("used", False), ("kept", True)):
            out[name] += file_diff(p, *(merge.dumps({k: v for k, v in x.items() if (k in keys) == mine})
                                        for x in (o, n)))
    return out


def elsewhere(r, old, new, me):
    """incoming()'s lines in one list, for `sync status`: each says itself when it doesn't apply here."""
    i = incoming(r, old, new, me)
    return i["used"] + ["%s (this machine keeps its own value)" % x for x in i["kept"]] + \
        ["%s (only on %s)" % (x, m) for m, x in i["own"]]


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


def noting(pick):
    """(pick, dropped): the same pick, with each conflict it gave the other side noted in dropped as (file, key)."""
    dropped = []

    def noted(c, machine, here):
        side = pick(c, machine, here)
        if side == "there":
            dropped.append((c.file, c.key))
        return side
    return noted, dropped


def lines(title, items, out):
    if items:
        out.append(title)
        out += ["  " + i for i in items]


def conflict_lines(st):
    out = []
    for c in st.get("conflicts") or []:
        mine = c["here_machine"].split(" + ")[0] == st["machine"]
        mark = "here (%s)" % c["here_machine"] if mine else c["here_machine"]
        out.append("  %s\n    %s: %s\n    %s: %s" % (c["name"], mark, c["here"], c["machine"], c["there"]))
    return out


def unused_lines(st, out):
    """What others changed that changes nothing on this machine."""
    lines("Changed on the other machines, but this machine keeps its own value:", st.get("kept_own"), out)
    lines("The other machines' own values (not used here):",
          ["%s: %s" % (m, x) for m, x in st.get("others_own") or []], out)


def report(a, st, joined=False):
    if a.json:
        print(json.dumps(st, indent=1, ensure_ascii=False))
        return CONFLICT if st["state"] == "conflict" else 1 if st["state"] == "error" else 0
    out = []
    for w in st.get("warnings") or []:
        out.append(w + ".")
    if st["state"] == "conflict":
        out.append("Stopped: the same setting changed here and on another machine. Nothing was written here.")
        out += conflict_lines(st)
        out.append("Pick in a terminal (nightdrive sync), or keep one side for all: nightdrive sync --keep here|there")
        print("\n".join(out))
        return CONFLICT
    if st["state"] == "error":
        print("\n".join(out + [st["error"]]), file=sys.stderr)
        return 1
    if st["state"] == "dry_run":
        lines("Changed here since the last sync (would be sent):", st.get("here"), out)
        lines("Would change here:", st.get("would_change"), out)
        unused_lines(st, out)
        if joined and not st.get("machines") and not st.get("reinstalled"):
            out.append("The first machine: its settings would go on the Hub, for the others to take.")
        elif not any(st.get(k) for k in CHANGES):
            out.append("Nothing to sync: the settings are the same here as on the machines fetched.")
        print("\n".join(out))
        return 0
    lines("Sent from here:" if st.get("sent") else "Changed here (waits to be sent):", st.get("here"), out)
    lines("Changed here from the other machines:", st.get("would_change"), out)
    unused_lines(st, out)
    if joined:
        out.append("Joined as %s. %s" % (st["machine"], "Its settings from before are back, with the other machines' "
                                         "changes since." if st.get("reinstalled") else "The settings are the other machines' now; this machine's own "
                                         "stay in the history." if st.get("machines") else
                                         "The first machine: its settings are the ones the others take."))
    elif not any(st.get(k) for k in CHANGES):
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
        out.append("The last sync stopped: the same setting changed here and on another machine.")
        out += conflict_lines(st)
        out.append("Pick in a terminal: nightdrive sync")
    elif st.get("state") == "error":
        out.append("The last sync failed: %s" % st.get("error"))
    if st.get("hub") not in (None, "ok"):
        out.append("The last try (%s) %s%s." % (
            st.get("last_try"), "didn't reach the Hub" if st["hub"] == "offline" else "failed at the Hub", ": what changed here goes with the next sync" if st.get("here") else ""))
    missing = (st.get("programs") or {}).get("missing") or []
    if missing:
        out.append("%d program%s from the other machines to install here: nightdrive sync programs install"
                   % (len(missing), "" if len(missing) == 1 else "s"))
    gone = [r["name"] for r in (st.get("programs") or {}).get("removed_here") or [] if isinstance(r, dict)]
    if gone:
        out.append("Removed on another machine, still installed here: %s" % ", ".join(gone))
    lines("Changed here, not sent yet:", st.get("here"), out)
    for m, items in sorted((st.get("elsewhere") or {}).items()):
        lines("Changed on %s (as last fetched):" % m, items, out)
    if st.get("state") != "conflict" and not st.get("here") and not any((st.get("elsewhere") or {}).values()):
        out.append("Nothing changed here or in what was last fetched (nightdrive sync --dry-run fetches).")
    print("\n".join(out))
    return 0
