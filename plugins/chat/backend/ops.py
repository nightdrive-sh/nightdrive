"""A channel's operators (#5202), for the people panel's Ops: from the marks in a NAMES reply and from MODE +o / -o.

Who counts: the marks of an operator or more (~ owner, & admin, @ op), not % (half-op) or + (voice). The letters and
marks come from the server's ISUPPORT PREFIX, (qaohv)~&@%+ where it says none. A MODE's parameters are read as
ISUPPORT CHANMODES says: a list mode (A) and a key (B) always take one, a limit (C) only when set, D none; a prefix
mode always takes the name.
"""

DEFAULT_PREFIX = "(qaohv)~&@%+"
OP_MARKS = "~&@"


def prefix(isupport):
    """→ (letters, marks) of the server's prefix modes, in the same order: ("qaohv", "~&@%+")."""
    v = isupport.get("PREFIX") or DEFAULT_PREFIX
    if not v.startswith("(") or ")" not in v:
        v = DEFAULT_PREFIX
    letters, _, marks = v[1:].partition(")")
    return (letters, marks) if len(letters) == len(marks) else ("qaohv", "~&@%+")


def split_name(entry, isupport):
    """A NAMES entry ("@+otso", or "@otso!o@host" with userhost-in-names) → (nick, an operator or more)."""
    marks = prefix(isupport)[1]
    nick = entry.lstrip(marks)
    lead = entry[:len(entry) - len(nick)]
    return nick.split("!")[0], bool(set(lead) & set(OP_MARKS))


def changes(isupport, modes, params):
    """A channel MODE's mode string and parameters → [(nick, gave_op)] for each operator's mark set or taken."""
    letters, marks = prefix(isupport)
    op_letters = {letters[i] for i, m in enumerate(marks) if m in OP_MARKS}
    groups = (isupport.get("CHANMODES") or "beI,k,l,imnpst").split(",") + ["", "", "", ""]
    always, when_set = set(groups[0]) | set(groups[1]) | set(letters), set(groups[2])
    out, adding, args = [], True, list(params)
    for ch in modes:
        if ch in "+-":
            adding = ch == "+"
            continue
        if ch in always or (adding and ch in when_set):
            arg = args.pop(0) if args else ""
            if ch in op_letters and arg:
                out.append((arg, adding))
    return out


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
