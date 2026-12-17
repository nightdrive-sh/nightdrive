"""A channel's operators (#5202), for the people panel's Ops: from the marks in a NAMES reply and from MODE +o / -o.
Its voiced (+v) the same way, and its own flags (+t, +s …), for a name's menu and the channel's details (#5205).

Who counts: the marks of an operator or more (~ owner, & admin, @ op), not % (half-op) or + (voice). The letters and
marks come from the server's ISUPPORT PREFIX, (qaohv)~&@%+ where it says none. A MODE's parameters are read as
ISUPPORT CHANMODES says: a list mode (A) and a key (B) always take one, a limit (C) only when set, D none; a prefix
mode always takes the name.
"""

DEFAULT_PREFIX = "(qaohv)~&@%+"
OP_MARKS = "~&@"
VOICE_MARKS = "+"


def prefix(isupport):
    """→ (letters, marks) of the server's prefix modes, in the same order: ("qaohv", "~&@%+")."""
    v = isupport.get("PREFIX") or DEFAULT_PREFIX
    if not v.startswith("(") or ")" not in v:
        v = DEFAULT_PREFIX
    letters, _, marks = v[1:].partition(")")
    return (letters, marks) if len(letters) == len(marks) else ("qaohv", "~&@%+")


def split_name(entry, isupport, kind=OP_MARKS):
    """A NAMES entry ("@+otso", or "@otso!o@host" with userhost-in-names) → (nick, an operator or more); with kind
    VOICE_MARKS, (nick, voiced)."""
    marks = prefix(isupport)[1]
    nick = entry.lstrip(marks)
    lead = entry[:len(entry) - len(nick)]
    return nick.split("!")[0], bool(set(lead) & set(kind))


def _walk(isupport, modes, params):
    """A MODE's mode string and parameters → (letter, adding, its parameter or None), each read as ISUPPORT says."""
    letters = prefix(isupport)[0]
    groups = (isupport.get("CHANMODES") or "beI,k,l,imnpst").split(",") + ["", "", "", ""]
    always, when_set = set(groups[0]) | set(groups[1]) | set(letters), set(groups[2])
    adding, args = True, list(params)
    for ch in modes:
        if ch in "+-":
            adding = ch == "+"
            continue
        if ch in always or (adding and ch in when_set):
            yield ch, adding, args.pop(0) if args else ""
        else:
            yield ch, adding, None


def changes(isupport, modes, params, kind=OP_MARKS):
    """A channel MODE's mode string and parameters → [(nick, gave_op)] for each operator's mark set or taken; with
    kind VOICE_MARKS, each voice's."""
    letters, marks = prefix(isupport)
    wanted = {letters[i] for i, m in enumerate(marks) if m in kind}
    return [(arg, adding) for ch, adding, arg in _walk(isupport, modes, params) if ch in wanted and arg]


def flags(isupport, had, modes, params):
    """The channel's own flags (CHANMODES' D: t, s, n, m, i …) after a MODE or a 324 reply: a string of letters,
    sorted. Lists, keys, limits and people's marks aren't flags: what a menu asks is only +t and +s."""
    groups = (isupport.get("CHANMODES") or "beI,k,l,imnpst").split(",") + ["", "", "", ""]
    out = set(had)
    for ch, adding, arg in _walk(isupport, modes, params):
        if arg is None and ch in groups[3]:
            (out.add if adding else out.discard)(ch)
    return "".join(sorted(out))


def apply(had, given, names):
    """A channel's operators after changes' [(nick, gave_op)], a nick matched to names in any case (a server may spell
    it otherwise in a MODE than in NAMES) and kept as names has it."""
    spelt = {n.lower(): n for n in names}
    out = {n.lower(): n for n in had}
    for nick, on in given:
        k = nick.lower()
        if on:
            out[k] = spelt.get(k, nick)
        else:
            out.pop(k, None)
    return set(out.values())
