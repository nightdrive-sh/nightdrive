#!/usr/bin/python3 -I
"""`nightdrive sync`: the shared settings (~/.config/nightdrive/settings) the same on every machine (#3359, docs/sync.md).

  nightdrive sync join [--name NAME]   this machine joins: named (its hostname), it takes the settings on the Hub,
                                       or puts its own there as the first machine
  nightdrive sync [--dry-run] [--keep here|there] [--json]
                                       commits this machine's changes, fetches the others' bundles through the Hub,
                                       merges them, writes and applies what changed, sends its own bundle
  nightdrive sync status [--json]      what changed here since the last sync, and elsewhere (the bundles last fetched)
  nightdrive sync programs …           the programs installed where they are missing (ndsync_programs.py, #3361)

The folder is a git repository (ndsync_git.py); the Hub carries one git bundle per machine (`<machine>.bundle`,
config/hub/lib/settings_rule.py), so no two machines write one file. A merge is made key by key (ndsync_merge.py).
The same setting changed to two values stops the sync before anything is written: in a terminal it asks which to keep,
else it lists both and exits 3, and `--keep` picks one side for all. Run it again at any time: a Hub out of reach
merges what was fetched before and sends this machine's bundle later; one that stopped half-way finishes its apply.
"""
import argparse
import fcntl
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.normpath(os.path.join(HERE, "../../hub/lib")))
import ndsettings  # noqa: E402
import ndsettings_apply  # noqa: E402
import manifest  # noqa: E402
import ndsync_git as git  # noqa: E402
import ndsync_merge as merge  # noqa: E402
import ndsync_programs as programs  # noqa: E402
import ndsync_show as show  # noqa: E402
import apps  # noqa: E402
import cli as hubcli  # noqa: E402
import settings as hubsettings  # noqa: E402
import settings_rule as rule  # noqa: E402

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
BUSY_WAIT = 60      # seconds to wait for the Hub's own sync to let go of its lock
LOCK_WAIT = 30      # and for another settings sync, or a status's fetch


class Stop(Exception):
    """Ends the command with a line for the person (and exit 1)."""


class Changed(Exception):
    """A settings file changed while the sync ran: its merge is made again from the new one."""


def status_file():
    return rule.sync_dir() / "status.json"


def journal():
    return rule.sync_dir() / "apply.json"


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def repo(name=None):
    return git.Repo(ndsettings.folder(), name or rule.machine())


def lock(wait=LOCK_WAIT):
    """One sync (or status's fetch) at a time; a sync waits a moment for `sync status`, which holds it briefly."""
    rule.sync_dir().mkdir(parents=True, exist_ok=True)
    f = open(rule.sync_dir() / "lock", "w")
    deadline = time.time() + wait
    while True:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except BlockingIOError:
            if time.time() >= deadline:
                f.close()
                raise Stop("A settings sync is running already.")
            time.sleep(0.2)


def hub_sync():
    """The settings' collection synced with the Hub once: ("ok"|"offline"|"error", why)."""
    deadline = time.time() + BUSY_WAIT
    while True:
        try:
            st = hubcli.run_sync(only={rule.NAME: rule.SettingsRule()})
            break
        except hubsettings.Busy:
            if time.time() > deadline:
                return "error", "the Hub's own sync didn't finish in %d s" % BUSY_WAIT
            time.sleep(1)
        except LookupError:
            raise Stop("This computer hasn't joined a Hub: nightdrive hub join (Settings › Hub).")
    if st.get("state") == "offline":
        return "offline", st.get("error")
    rep = (st.get("collections") or {}).get(rule.NAME) or {}
    if st.get("state") in ("error", "hub_changed") or rep.get("error"):
        return "error", rep.get("error") or st.get("error")
    return "ok", None


def others(r, me, warnings):
    """{machine: its branch's commit} from the bundles fetched; a broken one is named in warnings and left out."""
    heads = {}
    d = rule.bundles_dir()
    for f in sorted(os.listdir(d)) if d.is_dir() else []:
        name = f[:-len(".bundle")]
        if f.startswith(".") or not f.endswith(".bundle") or name == me or not NAME_RE.match(name):
            continue
        try:
            heads[name] = r.fetch(str(d / f), name)
            r.files(heads[name])        # only settings files: one that isn't is never merged
        except git.GitError as e:
            heads.pop(name, None)
            warnings.append("%s's bundle can't be read (%s): left out" % (name, e))
    return heads


def merge_two(r, cur, h, machine, pick, here):
    """(the merge commit of cur and h, [(here, machine, conflict)]): cur's files are here's side (this machine's, or
    in a join the first other machine's)."""
    # After a criss-cross (two machines that each merged the other's) there are several best bases, and any one alone
    # would take a change back: they are merged with each other into one, as git's recursive strategy does, what they
    # can't agree on left UNKNOWN
    bases = r.merge_bases(cur, h)
    base = bases[0] if bases else None
    for other in bases[1:]:
        base, _ = merge_two(r, base, other, "base", lambda *x: "unknown", "base")
    bf, cf, hf = r.files(base), r.files(cur), r.files(h)
    out, conflicts = {}, []
    for path in sorted(set(bf) | set(cf) | set(hf)):
        b, c, t = bf.get(path), cf.get(path), hf.get(path)
        if c == t or b == t:
            v = c
        elif b == c:
            v = t
        else:
            v, cs = merge.merge_file(path, r.blob(b), r.blob(c), r.blob(t), lambda x: pick(x, machine, here))
            conflicts += [(here, machine, x) for x in cs]
        if v is not None:
            out[path] = v
    if conflicts:
        return None, conflicts
    return r.commit(r.tree(out), [cur, h], "Merge %s's settings" % machine), []


def merge_all(r, cur, heads, pick, here):
    """(cur with every head merged in, conflicts): a head cur has already is skipped, one that has cur taken whole.
    here names cur's side, and the machines merged into it so far ("a + b"), so a conflict's label says whose it is."""
    for machine, h in sorted(heads.items()):
        if r.is_ancestor(h, cur):
            continue
        if r.is_ancestor(cur, h):
            cur, here = h, "%s + %s" % (here, machine)
            continue
        cur, conflicts = merge_two(r, cur, h, machine, pick, here)
        if conflicts:
            return None, conflicts
        here = "%s + %s" % (here, machine)
    return cur, []


def read_file(path):
    try:
        with open(os.path.join(ndsettings.folder(), path), "rb") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write_files(r, mine, result):
    """Puts result's files in place of mine's, only those that differ, and moves the branch to result. Under
    ndsettings' lock, and only while each file is still mine's: one changed meanwhile (the bar, a `theme set`) is
    Changed, and the sync starts its merge again with it. Returns the changed paths."""
    mf, rf = r.files(mine), r.files(result)
    paths = sorted(p for p in set(mf) | set(rf) if mf.get(p) != rf.get(p))
    with ndsettings._locked():
        for p in paths:
            if read_file(p) != r.blob(mf.get(p)):
                raise Changed(p)
        # Before the first write: a sync cut off after it still applies them the next time (finish())
        hubsettings.write_json(journal(), paths)
        for p in paths:
            full = os.path.join(ndsettings.folder(), p)
            if p in rf:
                os.makedirs(os.path.dirname(full), exist_ok=True)
                hubsettings.write_atomic(full, r.blob(rf[p]))
            elif os.path.exists(full):
                os.unlink(full)
        r.set_head(result, mine)
    return paths


def apply(paths, out):
    """Runs each changed file's command (ndsettings_apply.APPLY), once each; a failure is said, not fatal."""
    ndsettings_apply.run(paths, out, rule.machine())
    journal().unlink(missing_ok=True)


def own_bundle(r, me):
    """Whether the name is free for this machine: no bundle of it on the Hub, or one whose commit this repository has
    made (the sync's state folder wiped, a join again). A reinstalled machine without its history joins as another."""
    path = rule.bundles_dir() / ("%s.bundle" % me)
    if not path.exists():
        return True
    head, theirs = r.head(), r.bundle_head(str(path))
    try:
        return bool(head and theirs and r.is_ancestor(theirs, head))
    except git.GitError:
        return False        # a commit this repository hasn't got


def finish(warnings):
    """A sync cut off between its writes and its apply: the apply now."""
    paths = hubsettings.read_json(journal())
    if isinstance(paths, list) and paths:
        apply(paths, warnings)


def send_bundle(r, me, hub):
    """This machine's bundle, written when its branch moved since, and sent when the Hub answered this sync (else the
    Hub's own sync sends it, its timer or the next `nightdrive sync`): ("ok", None) once the Hub has it."""
    dest = rule.bundles_dir() / ("%s.bundle" % me)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() or r.bundle_head(str(dest)) != r.head():
        r.bundle(str(dest))
    return hub_sync() if hub == "ok" else (hub, None)


def on_hub(r, me):
    """The commit of this machine's settings the Hub has, or None when not known. What follows it waits to be sent: a
    sync whose Hub was out of reach, or that stopped on a conflict, has committed it already (#5018). The Hub's own
    sync sends the bundle too, without a word to the settings' sync: its manifest says whether it has."""
    path = rule.bundles_dir() / ("%s.bundle" % me)
    sent = (manifest.Manifest(rule.NAME).entries.get(path.name) or {}).get("h")
    ref = r.ref(git.SENT)
    try:
        if sent and sent == manifest.file_hash(path):
            head = r.bundle_head(str(path))
            # SENT may be past it: with the others' changes merged since. GitError: a repository made anew since
            if head and not (ref and r.is_ancestor(head, ref)) and r.is_ancestor(head, head):
                return head
    except git.GitError:
        pass
    return ref


def met(r, me, host):
    """The last commit this machine shares with the machine in sync named as its hostname, None when it has never
    synced with one. Before others(), which fetches that one's bundle in a first join too."""
    head, theirs = r.head(), r.ref("refs/remotes/%s/main" % host) if host != me else None
    return r.merge_base(head, theirs) if head and theirs else None


def own_files(r, mine, me, host, shared):
    """This machine's own values among mine's files: ({path under its name: blob}, the paths they are at now). Before
    joining they are under its hostname (ndsettings.machine()), and its name's own win. Where another machine syncs as
    that hostname (shared, met()), only what differs from what came from it."""
    files, carried = r.files(mine), r.files(shared)
    own, at = {}, set()
    for name in (host, me):
        prefix = "machines/%s/" % name
        for p, o in files.items():
            if p.startswith(prefix) and (name == me or carried.get(p) != o):
                own["machines/%s/%s" % (me, p[len(prefix):])] = o
                at.add(p)
    return own, at


def joined(r, me, host, mine, result, own, taken):
    """A join's result: result (the settings on the Hub, or this machine's own as the first) with this machine's own
    values kept (own), moved from its hostname to its name. Made in the tree, so the folder moves only with a join's
    write, never when it fails."""
    rf, mf = r.files(result), r.files(mine)
    # taken: another machine syncs as this one's hostname. The folder of that name is that machine's values then, and
    # taking it away here would take it from every machine (#5026)
    gone = ("machines/%s/" % me,) + (() if taken else ("machines/%s/" % host,))
    files = dict({p: o for p, o in rf.items() if not p.startswith(gone)}, **own)
    # What this machine had on its program list (installed before it joined, its seed) joins the Hub's (#3361): the
    # others install it too
    theirs = programs.load(r.blob(rf.get("programs.json")))
    both = dict(programs.load(r.blob(mf.get("programs.json"))), **theirs)
    if both != theirs:
        files["programs.json"] = ndsettings.dumps(both).encode()
    tree = r.tree(files)
    if tree == r.text("rev-parse", result + "^{tree}") and r.is_ancestor(mine, result):
        return result
    return r.commit(tree, [mine, result] if mine != result else [mine], "%s joins: the settings on the Hub" % me)


def run(a, me, joining=False):
    """One sync (join's too): returns the status it wrote."""
    host = ndsettings.machine()     # before joining: the hostname, the folder this machine's own values are in
    st = hubsettings.read_json(status_file(), {}) or {}
    st.update(machine=me, last_try=now(), error=None, conflicts=[], warnings=[], applied=[], dry_run=bool(a.dry_run))
    warnings = st["warnings"]
    if not a.dry_run:
        finish(warnings)
    r = repo(me)
    if not r.exists():
        r.init()
    elif not a.dry_run:
        r.ensure_ignore()       # an older one leaves the folders out
    before = on_hub(r, me)      # before this: it sends what waited, which the report then says it sent
    hub, why = hub_sync()
    if joining and hub != "ok":
        raise Stop("The Hub can't be reached (%s): joining needs it, to see the names taken and take the settings "
                   "there. Nothing changed; try again once it is in reach." % why)
    if joining and not own_bundle(r, me):
        raise Stop("Another machine syncs its settings as %s already: nightdrive sync join --name OTHER" % me)
    st["hub"] = hub
    if hub != "ok":
        warnings.append("The Hub is out of reach (%s): merged with what was fetched before" % why
                        if hub == "offline" else "The Hub's sync failed: %s" % why)
    shared = met(r, me, host) if joining else None
    heads = others(r, me, warnings)
    # Its bundle, as one that can't be read isn't in heads. As the first machine, nothing but a past sync tells
    taken = bool(shared or heads and host != me and (rule.bundles_dir() / ("%s.bundle" % host)).exists())
    st["machines"] = sorted(heads)
    pick = show.asker(a, me)
    for _ in range(3):
        head = r.head()
        # Not known (a sync from before SENT): as if the last one was sent. None: nothing is, a join cut short
        known = on_hub(r, me) or (head if st.get("last_ok") else None)
        if known and not a.dry_run:
            r.set_sent(known)       # before this sync's bundle takes the place of the one the Hub has
        mine = r.snapshot(head, "Settings changed on %s" % me if head else "%s's settings before joining" % me)
        # A join's own values are replaced by the Hub's, so none of them is sent; the first machine's are all sent,
        # but none of them changed
        st["here"] = [] if joining else show.diff(r, before or known, mine)
        own, at = own_files(r, mine, me, host, shared) if joining else ({}, ())
        if joining and heads:
            first = sorted(heads)[0]
            theirs, conflicts = merge_all(r, heads[first], {m: h for m, h in heads.items() if m != first}, pick, first)
            known = theirs
            result = theirs and joined(r, me, host, mine, theirs, own, taken)
        else:
            result, conflicts = merge_all(r, mine, heads, pick, me)
            if joining and result:
                result = joined(r, me, host, mine, result, own, taken)     # the first: its values under its name
        # A join moves this machine's own values from its hostname to its name, which changes nothing
        old = r.tree(dict({p: o for p, o in r.files(mine).items() if p not in at}, **own)) if joining else mine
        got = show.incoming(r, old, result or old, me)
        st.update(would_change=got["used"], kept_own=got["kept"], others_own=got["own"])
        if result:
            # Taken off the list elsewhere (a join's own list is replaced, not removed); a dry run's list as it would be
            # Kept with those an earlier sync took off but didn't get to say (--no-programs, a check that failed):
            # its after_sync empties it once they are in the status's removed_here
            st["programs_removed"] = [] if joining else sorted(set(st.get("programs_removed") or []) | set(
                programs.removed(*(r.blob(r.files(c).get(programs.AREA + ".json")) for c in (mine, result)))))
            if a.dry_run:
                st["_programs_view"] = programs_view(r, result, me)
        if conflicts:
            st.update(state="conflict", conflicts=[dict(c.as_json(), here_machine=h, machine=m) for h, m, c in conflicts])
            if not a.dry_run and mine != head:
                r.set_head(mine, head)      # this machine's own changes committed: the next sync has them
            break
        if a.dry_run:
            st["state"] = "dry_run"
            break
        if mine != head:
            r.set_head(mine, head)
        try:
            st["applied"] = write_files(r, mine, result)
        except Changed:
            continue
        if joining:
            (rule.sync_dir() / "machine").write_text(me + "\n")
        if known:
            # The others' changes merged now aren't this machine's to send; said before the apply, which may be cut off
            r.set_sent(merge_all(r, known, heads, lambda *x: "there", me)[0])
        apply(st["applied"], warnings)
        sent, why = send_bundle(r, me, hub)
        if hub == "ok" and sent != "ok":
            warnings.append("This machine's settings weren't sent (%s): they go with the next sync" % why)
        st.update(state="ok", sent=sent == "ok", hub=sent)
        if st["sent"]:
            st["last_ok"] = now()
            r.set_sent(r.head())
        break
    else:
        st.update(state="error", error="The settings kept changing during the sync: run it again")
    if not a.dry_run:
        hubsettings.write_json(status_file(), st)
    return st


def programs_view(r, commit, me):
    """The program list in a commit as this machine would use it (its own values over the shared ones)."""
    files = r.files(commit)

    def load(path):
        try:
            v = json.loads(r.blob(files.get(path)) or b"{}")
        except ValueError:
            return {}
        return v if isinstance(v, dict) else {}
    return ndsettings.merged(load("programs.json"), load("machines/%s/programs.json" % me))


def seed(st_warnings):
    """What was installed here before the program list kept track goes on it, once (ndsync_programs.seed)."""
    try:
        return programs.seed()
    except Exception as e:      # noqa: BLE001 — the programs never stop the settings' sync
        st_warnings.append("The programs installed here couldn't be read (%s): read again with the next sync" % e)
        return []


def with_programs(a, st, joined=False):
    """The report, with the programs this machine lacks: in a terminal they are offered at once (asked first), else
    named with the command that installs them. A failed install is said, and the sync's own exit status stays."""
    view = st.pop("_programs_view", None)
    p = None
    if st.get("state") in ("ok", "dry_run") and not a.no_programs:
        try:
            p, system = programs.after_sync(st, view if view is not None else programs.view())
        except Exception as e:      # noqa: BLE001 — as above
            st.setdefault("warnings", []).append("The programs couldn't be checked: %s" % e)
    rc = show.report(a, st, joined=joined)
    if p is None or a.json:
        return rc
    offer = p["missing"] and not a.dry_run and sys.stdin.isatty()
    for line in programs.report_lines(st, a.dry_run, offer):
        print(line)
    if offer:
        print()
        try:
            programs.install(p, system, tty=True)
        except programs.Stop as e:
            print(e)
    return rc


def cmd_join(a):
    me = rule.machine()
    if me:
        if a.name and a.name != me:
            raise Stop("This machine syncs as %s already." % me)
        print("This machine syncs its settings as %s already: syncing." % me)
        return cmd_sync(a)
    me = a.name or apps.host()
    if not NAME_RE.match(me):
        raise Stop("%r can't be a machine's name: letters, digits, - and _, at most 32 (--name NAME)" % me)
    ndsettings.migrate()        # the files from before, into the folder that is committed
    warnings = []
    if not a.dry_run:
        seed(warnings)          # kept through the join (joined())
    with lock():
        st = run(a, me, joining=True)
    st["warnings"] = warnings + st.get("warnings", [])
    return with_programs(a, st, joined=True)


def cmd_sync(a):
    me = rule.machine()
    if not me:
        raise Stop("This machine hasn't joined the settings sync: nightdrive sync join")
    warnings = []
    if not a.dry_run:
        ndsettings.migrate()    # files from before (a pull without nightdrive update): in before another's come
        seed(warnings)
    with lock():
        st = run(a, me)
    st["warnings"] = warnings + st.get("warnings", [])
    return with_programs(a, st)


def here_now(r, head):
    """What changed in the files since a commit, read without committing (status runs often)."""
    hf = r.files(head)
    folder = ndsettings.folder()
    names = set(hf)
    for d, dirs, files in os.walk(folder):
        dirs[:] = [x for x in dirs if x != ".git"]
        names |= {p for p in (os.path.relpath(os.path.join(d, f), folder) for f in files) if git.FILE_RE.fullmatch(p)}
    out = []
    for p in sorted(names):
        old, new = r.blob(hf.get(p)), read_file(p)
        if old != new and p != ".gitignore":
            out += programs.changes(old, new) if p == "programs.json" else merge.changes(p, old, new)
    return out


def cmd_status(a):
    me = rule.machine()
    st = hubsettings.read_json(status_file(), {}) or {}
    st.update(joined=bool(me), machine=me)
    r = repo(me)
    if me and r.exists():
        head = r.head()
        st["here"] = here_now(r, on_hub(r, me) or (head if st.get("last_ok") else None))
        try:
            held = lock(wait=0)
        except Stop:
            st["syncing"] = True        # its fetches would race this one's: what changed elsewhere waits for it
            return show.status(a, st)
        with held:
            warnings = []
            heads = others(r, me, warnings)
            st["elsewhere"] = {m: show.elsewhere(r, r.merge_base(head, h) if head else None, h, me)
                               for m, h in heads.items() if not head or not r.is_ancestor(h, head)}
            st["status_warnings"] = warnings
    return show.status(a, st)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["programs"]:
        return programs.main(argv[1:])
    p = argparse.ArgumentParser(prog="nightdrive sync", description=__doc__.split("\n\n")[0])
    p.add_argument("what", nargs="?", choices=("join", "status"), help="join this machine, or show the status")
    p.add_argument("--name", help="join: this machine's name in sync (default: its hostname)")
    p.add_argument("--dry-run", action="store_true", help="say what a sync would change, and change nothing")
    p.add_argument("--keep", choices=("here", "there"), help="a conflict's side to keep, for every conflict")
    p.add_argument("--no-programs", action="store_true", help="don't check or offer the programs missing here")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        return {"join": cmd_join, "status": cmd_status}.get(a.what, cmd_sync)(a)
    except (Stop, git.GitError, ndsettings.SettingsError) as e:
        if a.json:
            # Settings › Hub reads it: a failure says so there instead of the last sync's time standing
            print(json.dumps({"state": "error", "error": str(e), "joined": bool(rule.machine()),
                              "machine": rule.machine()}))
        else:
            print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
