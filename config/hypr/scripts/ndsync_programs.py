#!/usr/bin/python3 -I
"""The programs `nightdrive sync` installs where they are missing (#3361, docs/sync.md › Programs): what you installed
yourself on any machine, kept in the shared settings' programs.json, one key each:

  "dnf:htop": {}, "flatpak:org.gimp.GIMP": {}, "plugin:home-assistant": {},
  "plugin:my_ext": {"url": "https://…"}  (an external plugin: where it is added from),
  "webapp:clockify": {"name": "Clockify", "url": "https://…"}

As keys of one JSON file they merge as a set: what any machine added or removed. A key this machine's own values
(machines/<machine>/programs.json) set to null is never installed here (`skip`). Only added by sync, never removed: a
program removed on another machine leaves the list, and sync says so here where it is still installed. One only taken
off the list (`forget`) was removed nowhere, so nothing is said of it: a removal leaves its mark beside the list
("removed:dnf:htop": {}), in the same write, and only a key with one is said (#5031).

The list follows what you install and remove: Launcher › Install and Remove, `nightdrive software`, Claude's tools,
`nightdrive plugins install|remove`, an app's own install and uninstall (kit/app.sh), webapp-add and webapp-remove call `add` and `removed`. What was installed before
that is read once on each machine (`seed`): your own Flatpak apps and web apps, and the plugins you installed that
aren't installed by default. dnf packages from before aren't: Fedora's own and Nightdrive's would come along.

  nightdrive sync programs [--json]                 the list, and each one's state on this machine
  nightdrive sync programs install [--yes] [--json] installs the missing ones, after saying what comes (asks first)
  nightdrive sync programs skip|unskip SRC ID       never install it on this machine, or again
  nightdrive sync programs add|forget SRC ID        put one on the list or take it off, removing it nowhere
  nightdrive sync programs removed SRC ID           it was uninstalled here (what removes programs calls this)
  SRC: dnf, flatpak, plugin or webapp (add webapp SLUG NAME URL)
"""
import json
import os
import re
import sys
from collections import namedtuple

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import ndsettings  # noqa: E402
import ndsync_system  # noqa: E402

AREA = "programs"
KINDS = ("plugin", "dnf", "flatpak", "webapp")      # the order they install in (ndsync_system.install)
SHOWN = {"plugin": "Nightdrive", "dnf": "dnf", "flatpak": "Flatpak", "webapp": "web app"}
# What an id may be: the commands that install it take a name starting with - as an option, and dnf a URL or a path
ID_RE = {
    "dnf": re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}$"),
    "flatpak": re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+){2,}$"),
    "plugin": re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$"),
    "webapp": re.compile(r"^[a-z0-9-]{1,64}$"),
}
WEB_URL = re.compile(r"^https?://[^\s\"'`\\<>]{1,2000}$")
GIT_URL = re.compile(r"^(https://|ssh://|git@)[^\s\"'`\\]{1,500}$")
MARK = "removed:"       # + a program's key: it left the list because it was uninstalled, not by forget
EXIT_FAILED = 1

Entry = namedtuple("Entry", "kind id value key")


class Stop(Exception):
    pass


def seeded_mark():
    state = os.environ.get("XDG_STATE_HOME") or os.path.join(ndsettings.home(), ".local/state")
    return os.path.join(state, "nightdrive/sync/programs-seeded")


def status_file():
    return os.path.join(os.path.dirname(seeded_mark()), "status.json")


def entry(key, value):
    """The Entry of one key of the list, or None for one this can't install (a bad id or address: the list comes
    from other machines, and each value ends up in a command)."""
    kind, _, ident = key.partition(":")
    if kind not in ID_RE or not ID_RE[kind].match(ident) or not isinstance(value, dict):
        return None
    if kind == "webapp":
        name, url = value.get("name"), value.get("url")
        if not isinstance(name, str) or not 0 < len(name) <= 80 or re.search(r"[\x00-\x1f\x7f]", name) or \
                not isinstance(url, str) or not WEB_URL.match(url):
            return None
        # webapp-add names its file after the name: another id would never be seen as installed, and its install
        # would write over the web app (and its profile, its logins) that has the name's file
        if slugify(name) != ident:
            return None
    if kind == "plugin" and value.get("url") is not None and \
            not (isinstance(value["url"], str) and GIT_URL.match(value["url"])):
        return None
    return Entry(kind, ident, value, key)


def slugify(name):
    """webapp-add's slugify: lower case, a space as -, only a-z 0-9 -."""
    # ASCII only, as tr works on bytes there: Python's lower() makes the Kelvin sign a k, which webapp-add drops
    ascii_name = "".join(c for c in name if c < "\x80")
    return "".join(c for c in ascii_name.replace(" ", "-").lower() if c in "abcdefghijklmnopqrstuvwxyz0123456789-")


def load(b):
    """programs.json's bytes as a dict ({} when missing or broken), the marks of the removed ones in it."""
    try:
        v = json.loads(b) if b else {}
    except ValueError:
        return {}
    return v if isinstance(v, dict) else {}


def unmarked(values):
    """The list alone, without the marks of the removed ones."""
    return {k: v for k, v in values.items() if not k.startswith(MARK)}


def joined(mine, theirs):
    """A joining machine's list with the Hub's: the Hub's values and marks, but none for what comes back on it."""
    mine = unmarked(mine)
    return dict(mine, **{k: v for k, v in theirs.items() if k[len(MARK):] not in mine or not k.startswith(MARK)})


def entries(values):
    """(the valid entries of {key: value}, in install order, [the keys left out])."""
    good, bad = [], []
    for k in sorted(unmarked(values)):
        e = entry(k, values[k])
        (good.append(e) if e else bad.append(k))
    good.sort(key=lambda e: (KINDS.index(e.kind), e.id))
    return good, bad


def label(e, system=None):
    if e.kind == "webapp":
        return e.value.get("name") or e.id
    if e.kind == "plugin" and system is not None:
        return (system.plugins().get(e.id) or {}).get("name") or e.id
    return e.id


def shown(e, system=None):
    return "%s (%s)" % (label(e, system), SHOWN[e.kind])


def key_of(kind, ident):
    k = "%s:%s" % (kind, ident)
    if kind not in ID_RE or not ID_RE[kind].match(ident or ""):
        raise Stop("Not a program sync can install: %s (SRC is dnf, flatpak, plugin or webapp)" % k)
    return k


# --- The list --------------------------------------------------------------------------------------------------------

def view():
    """The list as this machine uses it: the shared one without what this machine skips."""
    return ndsettings.read(AREA)


def skipped():
    """The keys this machine never installs (its own values' nulls)."""
    return sorted(k for k, v in ndsettings._load(ndsettings.here_path(AREA)).items() if v is None)


def add(kind, ident, value=None):
    """On the list for every machine; installed here, so not skipped here any more."""
    k = key_of(kind, ident)
    value = value or {}
    if entry(k, value) is None:
        raise Stop("Not a program sync can install: %s %s" % (k, json.dumps(value)))
    ndsettings.share(AREA, [k])
    shared = ndsettings._load(ndsettings.path(AREA))
    if shared.get(k) != value or MARK + k in shared:
        ndsettings.update(AREA, {k: value, MARK + k: None})
    drop_from_status([k], ("removed_here",))


def forget(kind, ident, url=None):
    """Off the list for every machine, and removed nowhere: the others say nothing of it, nor any more of an earlier
    removal."""
    keys = _keys(kind, ident, url)
    shared = ndsettings._load(ndsettings.path(AREA))
    _off(keys, {k: None for key in keys for k in (key, MARK + key) if k in shared})


def removed_here(kind, ident, url=None):
    """Uninstalled here: off the list for every machine, marked so that the others say it where they still have it.
    One skipped here stays on the list for the others, and skipped: taking it out here is what the skip was for."""
    keys = _keys(kind, ident, url)
    skip = skipped()
    drop_from_status([k for k in keys if k in skip], ("missing", "unavailable", "removed_here"))
    keys = [k for k in keys if k not in skip]
    if not keys:
        return
    shared = ndsettings._load(ndsettings.path(AREA))
    # One off the list already (removed elsewhere first, or forgotten) leaves its mark, or the lack of one, as it is
    _off(keys, {k: v for key in keys if key in shared for k, v in ((key, None), (MARK + key, {}))})


def _keys(kind, ident, url):
    """A program's keys. A web app takes the ready-made plugin of its name or address along (plugins.txt's
    `webapp URL`: Slack, WhatsApp)."""
    keys = [key_of(kind, ident)]
    if kind == "webapp":
        keys += ["plugin:" + i for i, u in plugin_webapps().items() if i == ident or (url and u == url)]
    return keys


def _off(keys, changes):
    ndsettings.share(AREA, keys)
    if changes:
        ndsettings.update(AREA, changes)
    drop_from_status(keys, ("missing", "unavailable", "removed_here"))


def plugin_webapps():
    """{plugin id: address} of plugins.txt's ready-made web apps."""
    out = {}
    try:
        with open(os.path.join(ndsync_system.ROOT, "plugins.txt")) as f:
            for line in f:
                p = line.rstrip("\n").split("|")
                if len(p) >= 6 and not line.lstrip().startswith("#") and p[5].startswith("webapp "):
                    out[p[0]] = p[5][len("webapp "):].strip()
    except OSError:
        pass
    return out


def seed(system=None):
    """Once on each machine: what was installed before the list kept track, added to it. Your own Flatpak apps (not
    those Nightdrive's plugins install), your web apps (a ready-made one as its plugin), and the plugins you installed
    that don't come by default (an external one with its address). Returns the keys added.

    Until #6186 it passed over every app of Nightdrive's, also those that come only when picked (bundled=no: Forge,
    Garage, Logs), so another machine never got them: a machine seeded before that reads those once more."""
    mark = seeded_mark()
    apps_mark = mark + "-apps"
    first = not os.path.exists(mark)
    if not first and os.path.exists(apps_mark):
        return []
    system = system or ndsync_system.system()
    found = _seed_others(system) if first else {}
    for i, p in system.plugins().items():
        if not p["installed"] or p["bundled"] or not (p["external"] or p["default"] != "on"):
            continue
        if first or (p["group"] == "app" and not p["external"]):
            url = system.plugin_url(i) if p["external"] else None
            found["plugin:" + i] = {"url": url} if url else {}
    shared = ndsettings._load(ndsettings.path(AREA))
    # The second reading comes after the list was in use: one removed on another machine since stays off it. One only
    # taken off it (forget) left no mark to tell by, and comes back this once
    new = {k: v for k, v in found.items() if k not in shared and entry(k, v) and (first or MARK + k not in shared)}
    if new:
        ndsettings.update(AREA, dict(new, **{MARK + k: None for k in new}))
    os.makedirs(os.path.dirname(mark), exist_ok=True)
    for path in ([mark] if first else []) + [apps_mark]:
        with open(path, "w") as f:
            f.write("\n".join(sorted(new)) + "\n")
    return sorted(new)


def _seed_others(system):
    """The seed's Flatpak apps and web apps."""
    found = {}
    ours = ndsync_system.nightdrive_flatpaks()
    for app in system.user_flatpaks():
        if app not in ours:
            found["flatpak:" + app] = {}
    ready = plugin_webapps()
    for slug, name, url in system.webapps():
        # A ready-made one is its plugin's, also with an address of your own (Slack's workspace): its file is the same
        if url not in ready.values() and slug not in ready:
            found["webapp:" + slug] = {"name": name, "url": url}
    return found


def removed(old, new):
    """The keys a sync took off the list (programs.json's bytes before and after)."""
    return sorted(set(unmarked(load(old))) - set(load(new)))


def changes(old, new):
    """programs.json's change as lines a person reads, for sync's report."""
    o, n = unmarked(load(old)), unmarked(load(new))
    out = []
    for k in sorted(set(o) | set(n)):
        if o.get(k) != n.get(k):
            e = entry(k, n.get(k, o.get(k)))
            what = shown(e) if e else k
            out.append("programs › %s: %s" % (what, "added" if k not in o else "removed" if k not in n else "changed"))
    return out


# --- This machine ----------------------------------------------------------------------------------------------------

def plan(values, system, removed_keys=(), away_keys=()):
    """What this machine lacks of values (the list as it uses it): {missing: [Entry], unavailable: [Entry] (missing,
    but the last install found it isn't for this machine: away_keys), installed: [Entry], removed_here: [Entry]
    (taken off the list elsewhere, still here), bad: [key]}."""
    ents, bad = entries(values)
    gone = []
    # A web app's name is off the list with it: the one still here has it
    names = {slug: name for slug, name, _ in system.webapps()} if any(
        k.startswith("webapp:") for k in removed_keys) else {}
    for k in removed_keys:
        ident = k.split(":", 1)[-1]
        web = {"name": ident, "url": "https://x"}
        e = k.startswith("webapp:") and entry(k, dict(web, name=names.get(ident, ident))) or \
            entry(k, web if k.startswith("webapp:") else {})
        if e and k not in values:
            gone.append(e)
    have = system.installed(ents + gone)
    lack = [e for e in ents if e.key not in have]
    # A plugin this Nightdrive hadn't got may have come with an update since: looked at again (cheap)
    away_keys = {k for k in away_keys if not (k.startswith("plugin:") and k[len("plugin:"):] in system.plugins())}
    return {"missing": [e for e in lack if e.key not in away_keys],
            "unavailable": [e for e in lack if e.key in away_keys], "installed": [e for e in ents if e.key in have],
            "removed_here": [e for e in gone if e.key in have], "bad": bad}


def as_json(p, system):
    def rows(es):
        return [{"key": e.key, "source": e.kind, "id": e.id, "name": label(e, system)} for e in es]
    return {"missing": rows(p["missing"]), "unavailable": rows(p.get("unavailable", [])),
            "removed_here": rows(p["removed_here"]), "not_here": skipped()}


def save_status(programs, looked=True):
    """The programs' part of sync's status (Settings › Hub and `sync status` show it). looked: programs comes from a
    plan, so what a sync without the programs left to be said (programs_removed) is in its removed_here now."""
    path = status_file()
    try:
        with open(path) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    if not isinstance(st, dict) or not st.get("machine"):
        return          # not syncing: no status to add to
    st["programs"] = programs
    if looked:
        st.pop("programs_removed", None)
    tmp = "%s.tmp%d" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(st, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def drop_from_status(keys, names):
    """Programs skipped, removed or put on the list here: off the status's lists of these names at once, as the next
    sync may be a day away."""
    try:
        with open(status_file()) as f:
            pr = json.load(f).get("programs")
    except (OSError, ValueError, AttributeError):
        return
    if isinstance(pr, dict):
        new = dict(pr, not_here=skipped(), **{
            name: [r for r in pr.get(name) or [] if r.get("key") not in keys] for name in names})
        if new != pr:
            save_status(new, looked=False)


def install(p, system, yes=False, tty=None):
    """Says what comes and what is skipped, asks (in a terminal, unless yes), installs, and says how it went. A
    failure is said and the rest go on. Returns the exit status: 1 when one failed."""
    tty = sys.stdin.isatty() if tty is None else tty
    missing = p["missing"] + p.get("unavailable", [])
    skip = skipped()
    if not missing:
        print("Every program on the list is installed here." + (
            " Not on this machine (your choice): %s." % ", ".join(skip) if skip else ""))
        return 0
    away = system.unavailable(missing)
    todo = [e for e in missing if e.key not in away]
    # What isn't for this machine is kept apart, so Settings › Hub doesn't offer it again and again: before the
    # question, as a no (or Ctrl-C) to the rest doesn't change it. What the last look found stands where the source
    # couldn't be asked now (offline).
    apart = set(away) | {e.key for e in p.get("unavailable", []) if e.kind in system.unasked}

    def keep(missing_now):
        save_status(as_json(dict(p, missing=[e for e in missing_now if e.key not in apart],
                                 unavailable=[e for e in missing if e.key in apart]), system))
    keep(todo)
    if todo:
        print("From your other machines, to install here:")
        for e in todo:
            print("  %-10s %s" % (SHOWN[e.kind], label(e, system)) + (
                "  (added from %s)" % e.value["url"] if e.kind == "plugin" and e.value.get("url") else ""))
    if away:
        print("Not for this machine (%s), skipped:" % system.arch)
        for e in missing:
            if e.key in away:
                print("  %s: %s" % (shown(e, system), away[e.key]))
        print("  (never offered here again: nightdrive sync programs skip SRC ID)")
    if not todo:
        return 0
    if not yes:
        if not tty:
            raise Stop("Run it in a terminal to be asked (nightdrive sync programs install), or with --yes")
        try:
            answer = input("Install %s? [Y/n] " % ("it" if len(todo) == 1 else "these %d" % len(todo))).strip().lower()
        except EOFError:
            answer = "n"
        if answer not in ("", "y", "yes"):
            print("Nothing installed. One you don't want on this machine: nightdrive sync programs skip SRC ID")
            return 0
    res = system.install(todo)
    done = [e for e in todo if res.get(e.key) is None]
    failed = [e for e in todo if res.get(e.key) is not None]
    print()
    if done:
        print("Installed: %s." % ", ".join(shown(e, system) for e in done))
    for e in failed:
        print("Failed: %s: %s" % (shown(e, system), res[e.key]))
    if away:
        print("Skipped, not for %s: %s." % (system.arch, ", ".join(shown(e, system) for e in missing if e.key in away)))
    if skip:
        print("Not on this machine (your choice): %s." % ", ".join(skip))
    apart = set(away)           # what was tried now has its answer: a failure is offered again
    keep([e for e in todo if e not in done])
    return EXIT_FAILED if failed else 0


def carried(st, values):
    """(removed keys, unavailable keys) the last sync's status carries: a removal elsewhere is said until it is gone
    here, back on the list or forgotten (no mark in values, the list), and what the last install found isn't for this
    machine isn't offered again by Settings › Hub (an install looks again)."""
    last = st.get("programs") or {}
    gone = set(st.get("programs_removed") or []) | {r.get("key") for r in last.get("removed_here") or []
                                                    if isinstance(r, dict)}
    away = {r.get("key") for r in last.get("unavailable") or [] if isinstance(r, dict)}
    return sorted(k for k in gone if isinstance(k, str) and MARK + k in values), away


def last_status():
    try:
        with open(status_file()) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return {}
    return st if isinstance(st, dict) else {}


def after_sync(st, values):
    """sync's part: what this machine lacks of the list (values), in st["programs"] and the status Settings › Hub
    reads. Returns (the plan, the system) for the install that may follow."""
    system = ndsync_system.system()
    # The last sync's (status.json): a removal elsewhere is said until it is gone here or back on the list, and what
    # the last install found isn't for this machine isn't offered again by Settings › Hub (an install looks again)
    p = plan(values, system, *carried(st, values))
    st["programs"] = as_json(p, system)
    if st.get("state") == "ok":
        save_status(st["programs"])
    return p, system


def report_lines(st, dry_run, offered=False):
    """sync's lines about the programs: what is missing here (unless it is offered next) and what was removed
    elsewhere but is still here."""
    out = []
    pr = st.get("programs") or {}
    names = ["%s (%s)" % (r["name"], SHOWN[r["source"]]) for r in pr.get("missing", [])]
    if names and not offered:
        out.append(("Would offer to install here: %s." if dry_run else
                    "From your other machines, not installed here: %s. Install them: nightdrive sync programs install "
                    "(or Settings › Hub).") % ", ".join(names))
    gone = ["%s (%s)" % (r["name"], SHOWN[r["source"]]) for r in pr.get("removed_here", [])]
    if gone:
        out.append("Removed on another machine, still installed here: %s. Remove it here too: Launcher › System › "
                   "Remove." % ", ".join(gone))
    return out


# --- The command -----------------------------------------------------------------------------------------------------

def listing(system, as_json_out):
    values = view()
    p = plan(values, system, *carried(last_status(), values))
    skip = skipped()
    shared, _ = entries({k: v for k, v in ndsettings._load(ndsettings.path(AREA)).items() if k in skip})
    rows = [(e, "installed") for e in p["installed"]] + [(e, "missing") for e in p["missing"]] + \
           [(e, "unavailable") for e in p["unavailable"]] + [(e, "not here") for e in shared]
    rows.sort(key=lambda r: (KINDS.index(r[0].kind), r[0].id))
    if as_json_out:
        print(json.dumps({"programs": [{"key": e.key, "source": e.kind, "id": e.id, "name": label(e, system),
                                        "state": s} for e, s in rows], "bad": p["bad"]}, ensure_ascii=False))
        return 0
    if not rows:
        print("The list is empty: what you install from the launcher (or nightdrive software install) goes on it.")
    for e, s in rows:
        name = label(e, system)
        print(("%-11s %-10s %s" % (s, SHOWN[e.kind], e.id) + ("  %s" % name if name != e.id else "")).rstrip())
    for k in p["bad"]:
        print("left out (not something sync can install): %s" % k)
    return 0


def main(argv):
    as_json_out = "--json" in argv
    yes = "--yes" in argv
    args = [a for a in argv if a not in ("--json", "--yes")]
    cmd, rest = (args[0], args[1:]) if args else ("list", [])
    if len(rest) == 1 and ":" in rest[0]:
        rest = rest[0].split(":", 1)
    try:
        if cmd == "list" and not rest:
            return listing(ndsync_system.system(), as_json_out)
        if cmd == "install" and not rest:
            system = ndsync_system.system()
            values = view()
            return install(plan(values, system, *carried(last_status(), values)), system, yes=yes)
        if cmd == "add" and len(rest) == 4 and rest[0] == "webapp":
            add("webapp", rest[1], {"name": rest[2], "url": rest[3]})
            return 0
        if cmd == "add" and len(rest) == 2:
            url = ndsync_system.system().plugin_url(rest[1]) if rest[0] == "plugin" else None
            add(rest[0], rest[1], {"url": url} if url else None)
            return 0
        if cmd == "forget" and len(rest) in (2, 3):
            forget(*rest)
            return 0
        if cmd == "removed" and len(rest) in (2, 3):
            removed_here(*rest)
            return 0
        if cmd in ("skip", "unskip") and len(rest) == 2:
            k = key_of(*rest)
            if cmd == "skip":
                ndsettings.override(AREA, {k: None})
                drop_from_status([k], ("missing", "unavailable"))
                print("%s won't be installed on this machine (unskip undoes it)." % k)
            else:
                print("%s is installed here again by the next sync." % k if ndsettings.share(AREA, [k])
                      else "%s wasn't skipped here." % k)
            return 0
    except (Stop, ndsettings.SettingsError) as e:
        print(e, file=sys.stderr)
        return 1
    print(__doc__.split("\n\n")[-1].rstrip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
