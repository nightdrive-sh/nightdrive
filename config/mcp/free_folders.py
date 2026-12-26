"""The folders an area's tools use without asking (areas.py's `free`, #6069): Notes' folders the user picked in Settings
› Claude › Access. A call that stays wholly inside them runs whatever the area's rights say, No too, as the user chose
the folder apart from them. registry.py asks here before a call, undo.py before Claude's undo.

Where a call reaches is its own command's to say, as only it knows its files: the tool's `within` (mcp.json), run with
the call's command after a --, prints
    inside    everything it reads or changes is in the folders
    enters    it brings something from outside into them. Claude would then read, change and trash it unasked, so the
              strictest of the area's rights decides, not only the one a move needs
    outside   anything else: the area's own rights decide
It only sorts the calls. A call let through as inside runs with the folders in NIGHTDRIVE_MCP_WITHIN, and the command
keeps to them then too, so a file swapped or a title taken between the two looks reaches nothing outside.
"""

import run
from areas import RIGHTS

WORDS = ("inside", "enters", "outside")
STRICT = ("no", "ask", "allow")     # the strictest first


def names(folders):
    return ", ".join(folders)


def where(tool, argv, stdin):
    """inside, enters or outside; None when its command can't tell, which is then taken for the worst."""
    try:
        out, _, status = run.execute(tool, [*run.expand(tool.spec["within"], {}), "--", *argv[1:]], stdin,
                                     run.timeout_of(tool))
    except run.ToolError:
        return None
    said = out.strip()
    return said if status == 0 and said in WORDS else None


def weigh(tool, rules, right, argv, stdin, always=False):
    """(allow, ask or no; the folders a call let through keeps to, or None; a line for the card, or None) for a call
    that runs argv, by Access (rules) and the area's free folders. always: look where it reaches also when Access allows
    the whole area anyway (a once grant isn't spent on a call that needs none)."""
    decision = rules.decide(tool.cls, tool.area, right)
    free = rules.free(tool.area) if tool.spec.get("within") and tool.cls != "act" else []
    if not free:
        return decision, None, None
    values = [rules.value(tool.area, r) for r in RIGHTS]
    if set(values) == {"allow"} and not always:
        return decision, None, None
    at = where(tool, argv, stdin)
    if at == "inside":
        # Held to the folders only when they are why it runs: with the area's own Allow it may tell of the others too
        return "allow", None if decision == "allow" and not always else free, None
    if at == "outside":
        return decision, None, None
    return (min([decision, *values], key=STRICT.index), None,
            f"It would go where Claude reads, changes and trashes without asking: {names(free)}.")
