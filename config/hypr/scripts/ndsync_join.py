"""`nightdrive sync join`'s own part (ndsync.py): whether the machine's name is free, a reinstalled machine's old name taken
back (#5027), and this machine's own values (machines/<name>/, #3360) kept through the join.
"""
import contextlib

import ndsettings
import ndsync_git as git
import ndsync_merge as merge
import ndsync_programs as programs
import settings_rule as rule

# A reinstalled machine's bundle from before: not refs/remotes/<name>, which says another machine's was fetched
OLD = "refs/nightdrive/old"


def _bundle(me):
    return rule.bundles_dir() / ("%s.bundle" % me)


def _remote(me):
    return "refs/remotes/%s/main" % me


def own_bundle(r, me):
    """Whether the name is free for this machine: no bundle of it on the Hub, or one whose commit this repository has
    made (the sync's state folder wiped, a join again). Another machine's commit is here too once merged, but it was
    fetched under that machine's name, which a machine's own never is (others())."""
    path = _bundle(me)
    if not path.exists():
        return True
    head, theirs = r.head(), r.bundle_head(str(path))
    if r.ref(_remote(me)):
        return False
    try:
        return bool(head and theirs and r.is_ancestor(theirs, head))
    except git.GitError:
        return False        # a commit this repository hasn't got


def take_back(r, me):
    """The commit of the bundle this machine sent under its name before it was reinstalled, fetched to be merged as
    the others' are. GitError when it can't be read: the join stops, as it would send its own over it."""
    head = r.fetch(str(_bundle(me)), me, OLD)
    r.files(head)
    return head


def fetched(r):
    """The refs of the machines fetched so far."""
    return set(r.text("for-each-ref", "--format=%(refname)", "refs/remotes/").split())


def forget(r, refs):
    for ref in sorted(refs):
        r.git("update-ref", "-d", ref)


@contextlib.contextmanager
def trying(r, me):
    """A join that doesn't take the name (a dry run, a conflict, one that failed midway) leaves no ref of what it
    fetched: tried under another name, it has this machine's own bundle as another's (own_bundle()). Only one it got to
    merge stays: the next try tells by it which values came from that machine (met())."""
    before, head = (fetched(r), r.head()) if r.exists() else (set(), None)

    def merged(ref):
        now = r.head()
        return bool(now and now != head and r.is_ancestor(ref, now) and not (head and r.is_ancestor(ref, head)))
    try:
        yield
    finally:
        if rule.machine() != me and r.exists():
            with contextlib.suppress(git.GitError):     # what stopped the join is what is said
                forget(r, {ref for ref in fetched(r) - before if not merged(ref)} | {OLD})


def name_taken(r, me):
    """After the join: the name is this machine's own, also when it joins again."""
    forget(r, (OLD, _remote(me)))


def met(r, me, host):
    """The last commit this machine shares with the machine in sync named as its hostname, None when it has never
    synced with one. Before others(), which fetches that one's bundle in a first join too."""
    head, theirs = r.head(), r.ref(_remote(host)) if host != me else None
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


def kept(r, mine, result):
    """This machine's areas that no machine on the Hub has a file of (they run an older Nightdrive, or never chose
    anything there): they stay, as there is nothing to take in their place (#6184)."""
    rf, base = r.files(result), r.files(r.merge_base(mine, result))
    return [p for p in sorted(r.files(mine)) if "/" not in p and p.endswith(".json") and p != "programs.json"
            and p not in rf and p not in base]


def joined(r, me, host, mine, result, own, taken, again=False):
    """A join's result: result (the settings on the Hub, or this machine's own as the first) with this machine's own
    values kept (own), moved from its hostname to its name. Made in the tree, so the folder moves only with a join's
    write, never when it fails."""
    rf, mf = r.files(result), r.files(mine)
    # A repository with a past on the Hub has its own values whole: one gone from here was taken away here. A
    # reinstalled machine (again: its old name taken back) or a new one hasn't: the Hub's of its name are its values
    # from before, kept with those set here since over them (#5027)
    base = r.merge_base(mine, result)
    keep = again or not base
    if keep:
        bf = r.files(base)
        own = {p: merge.merge_file(p, r.blob(bf.get(p)), r.blob(o), r.blob(rf.get(p)), lambda c: "here")[0]
               for p, o in own.items()}
        own = {p: data for p, data in own.items() if data is not None}      # None: taken away there since
    # taken: another machine syncs as this one's hostname. The folder of that name is that machine's values then, and
    # taking it away here would take it from every machine (#5026)
    gone = (() if keep else ("machines/%s/" % me,)) + (() if taken or not base else ("machines/%s/" % host,))
    files = dict({p: o for p, o in rf.items() if not p.startswith(gone)}, **own)
    files.update({p: mf[p] for p in kept(r, mine, result)})
    # What this machine had on its program list (installed before it joined, its seed) joins the Hub's (#3361): the
    # others install it too
    theirs = programs.load(r.blob(rf.get("programs.json")))
    both = programs.joined(programs.load(r.blob(mf.get("programs.json"))), theirs)
    if both != theirs:
        files["programs.json"] = ndsettings.dumps(both).encode()
    tree = r.tree(files)
    if tree == r.text("rev-parse", result + "^{tree}") and r.is_ancestor(mine, result):
        return result
    return r.commit(tree, [mine, result] if mine != result else [mine], "%s joins: the settings on the Hub" % me)
