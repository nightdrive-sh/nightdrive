"""The signal catalogue: every signal Nightdrive sends, named and described in one place (Dashboard #3747 › Luettelo).

Each owner describes its own, as tools are in mcp.json: the core in config/signals/*.json, a plugin in
plugins/<id>/signals.json (the repo's and the external ones). A file is {"signals": [entry, …]}, an entry
  {"name": "mail.new", "kind": "event", "area": "mail", "summary": "…", "data": {"from": "…"},
   "examples": ["when Matti replies"], "source": "…"}
name is a topic (wire.py), or a family ending in .* (user.*: scripts' own); kind event, state or request (and a
request's name ends in .request); area the Access area that may read it (config/mcp/areas.py, or "signals" for the
desktop's own: power, devices, sessions); data each field's meaning; examples what a person would say (Claude reads
them to pick a signal); source what sends it, for the reader.

`nightdrive signals list` shows it, `watch` marks a topic missing from it, `plugin check` checks a plugin's file, and
catalog_test.py the core's. Claude's catalogue tool (#3755) reads the same.
"""
import glob, json, os, sys

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../.."))
EXTERNAL = os.path.expanduser("~/.local/share/nightdrive/plugins")
KEYS = {"name", "kind", "area", "summary", "data", "examples", "source"}
NEEDED = ("name", "kind", "area", "summary")
OWN_AREA = "signals"      # the desktop's own signals, an Access area of their own (#3755)

sys.path.insert(0, HERE)
import wire  # noqa: E402


def areas():
    """The Access areas a signal may belong to: config/mcp/areas.py's, and signals."""
    sys.path.insert(0, os.path.join(REPO, "config/mcp"))
    try:
        import areas as a
        return set(a.AREAS) | {OWN_AREA}
    finally:
        sys.path.pop(0)


def files(repo=REPO, external=EXTERNAL):
    """[(path, owner)]: the core's files, then each plugin's signals.json."""
    out = [(p, "core") for p in sorted(glob.glob(os.path.join(repo, "config/signals/*.json")))]
    for base in (os.path.join(repo, "plugins"), external):
        for p in sorted(glob.glob(os.path.join(base, "*", "signals.json"))):
            out.append((p, os.path.basename(os.path.dirname(p))))
    return out


def check_entry(e, known_areas):
    """What is wrong with one entry, as short texts (none when it's fine)."""
    if not isinstance(e, dict):
        return ["an entry that isn't an object"]
    out = [f"unknown key {k!r}" for k in sorted(set(e) - KEYS)]
    out += [f"no {k}" for k in NEEDED if not e.get(k)]
    name = e.get("name", "")
    family = isinstance(name, str) and name.endswith(".*")
    if name and not (wire.valid_topic(name[:-2] if family else name)):
        out.append(f"name {name!r}: lower case words joined by dots, or a family ending in .*")
    kind = e.get("kind")
    if kind and kind not in wire.KINDS:
        out.append(f"kind {kind!r}: {', '.join(wire.KINDS)}")
    if kind and isinstance(name, str) and not family and (kind == "request") != name.endswith(".request"):
        out.append("a request's name ends in .request, and only a request's")
    if e.get("area") and e["area"] not in known_areas:
        out.append(f"area {e['area']!r}: an Access area (config/mcp/areas.py) or {OWN_AREA}")
    if "summary" in e and not isinstance(e["summary"], str):
        out.append("summary: text")
    data = e.get("data", {})
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in data.items()):
        out.append("data: {field: what it is}")
    ex = e.get("examples", [])
    if not isinstance(ex, list) or not all(isinstance(x, str) for x in ex):
        out.append("examples: a list of texts")
    if "source" in e and not isinstance(e["source"], str):
        out.append("source: text")
    return out


def check_file(path, known_areas=None):
    """[(name or None, problem)] for one file: it parses, its entries are sound, no name twice."""
    known_areas = known_areas if known_areas is not None else areas()
    try:
        with open(path) as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        return [(None, f"doesn't parse: {e}")]
    entries = doc.get("signals") if isinstance(doc, dict) else None
    if not isinstance(entries, list):
        return [(None, 'a catalogue file is {"signals": [entry, …]}')]
    out, seen = [], set()
    for e in entries:
        name = e.get("name") if isinstance(e, dict) else None
        out += [(name, p) for p in check_entry(e, known_areas)]
        if name in seen:
            out.append((name, "named twice"))
        seen.add(name)
    return out


def load(repo=REPO, external=EXTERNAL):
    """(entries, problems): every sound entry, each with its owner, sorted by name; a bad file or entry is left out
    and told in problems as "path: name: problem", so one plugin's mistake doesn't hide the rest."""
    known = areas()
    entries, problems, owner_of = [], [], {}
    for path, owner in files(repo, external):
        bad = check_file(path, known)
        problems += [f"{path}: {n or '-'}: {p}" for n, p in bad]
        if any(n is None for n, _ in bad):
            continue
        broken = {n for n, _ in bad}
        for e in json.load(open(path))["signals"]:
            if e["name"] in broken:
                continue
            if e["name"] in owner_of:
                problems.append(f"{path}: {e['name']}: also in {owner_of[e['name']]}'s catalogue")
                continue
            owner_of[e["name"]] = owner
            entries.append({"data": {}, "examples": [], "source": "", **e, "owner": owner})
    entries.sort(key=lambda e: e["name"])
    return entries, problems


def known_matcher(entries):
    """topic → bool: in the catalogue, by name or by family (user.* covers user.anything)."""
    names = {e["name"] for e in entries}
    families = tuple(n[:-1] for n in names if n.endswith(".*"))     # "user."
    return lambda t: t in names or t.startswith(families)
