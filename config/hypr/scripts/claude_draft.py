"""What a running Claude Code session has in its input line, read from its terminal's screen (#3811): a message typed
into its window (schedule --to, a rule's --claude --to, Companion's send) is pasted after whatever is there, and its
Enter would send both, so a draft of the user's is waited for or refused instead.

The screen is read with kitty's remote control (`kitty @ get-text`), which Nightdrive's kitty.conf turns on for its
own socket (allow_remote_control socket-only, listen_on in $XDG_RUNTIME_DIR). The session's claude process has the
socket and its window's id in its environment (KITTY_LISTEN_ON, KITTY_WINDOW_ID), so no terminal is guessed at. In
another terminal, or a kitty started before that config, the line can't be read: None, and the caller decides.
The same socket takes a message in (companion/lib/kittysend.py), so target() makes sure the window is claude's own.

Claude Code draws its input as a box between two rules (─), its first line starting with ❯. A session with a name has
it in the top rule (#6090):

    ──────── Xcom ─
    ❯ half written thought
      second line
    ───────────────

Words with more rows than it has room for scroll in it: its top edge says ─── ↑ 5 more ───, and its first line has no ❯.
A dim text in an empty box is Claude Code's suggestion (Try "…"), not a draft.

    python3 claude_draft.py ADDRESS   prints the draft (exit 0), nothing for an empty line, exit 2 when unknown
"""
import collections, json, os, re, subprocess, sys

PROMPT = ("❯", "!")          # ! is its shell mode
RULE = re.compile(r"^─{8,}$")       # the box's bottom edge (it may have a label after it)
TOP = re.compile(r"^(─{8,}|\S.* ─+)$")         # its top edge, plain or with the session's name, which may fill it but for
                                                # the last ─; the ❯ under it and the bottom edge tell it from other lines
SCROLLED = re.compile(r"^─{2,} ↑ \d+ more ")     # …and with the words' beginning out of sight above
BELOW = re.compile(r"^─{2,} ↓ \d+ more ")        # its bottom edge with their end out of sight
CUT = "…"                            # what a draft begins with when its beginning is out of sight
STYLE = re.compile(r"\x1b\[([0-9;:]*)m")
ESCAPE = re.compile(r"\x1b(?:\[[0-9;:?<>=]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|.)")
END = 60                             # lines from the end looked through when the window is scrolled back
TIMEOUT = 5                          # seconds for hyprctl and kitty to answer

Target = collections.namedtuple("Target", "sock win")       # a kitty window: its kitty's socket, its id there


class Gone(ValueError):
    """No one session to type into in that window. The words say why, for the user."""


def _children():
    """pid → its children's pids, from /proc."""
    kids = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as f:
                stat = f.read()
        except OSError:
            continue
        ppid = int(stat[stat.rfind(")") + 2:].split()[1])
        kids.setdefault(ppid, []).append(int(name))
    return kids


def _comm(pid):
    try:
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip()
    except OSError:
        return ""


def _claudes(address):
    """The claude processes under a window (its terminal's pid, from hyprctl), not those a claude started: several in
    a terminal with splits or tabs. Gone when the window is, or Hyprland doesn't say."""
    try:
        clients = json.loads(subprocess.run(["hyprctl", "-j", "clients"], capture_output=True, text=True,
                                            timeout=TIMEOUT).stdout or "null")
    except (OSError, subprocess.SubprocessError, ValueError):
        clients = None
    if not isinstance(clients, list):
        raise Gone("Hyprland didn't answer")
    root = next((c.get("pid") for c in clients if c.get("address") == address), None)
    if not root:
        raise Gone("Its window is closed")
    kids, todo, found = _children(), [root], []
    while todo:
        pid = todo.pop(0)
        if pid != root and _comm(pid) == "claude":
            found.append(pid)
        else:
            todo += kids.get(pid, [])
    return found


def _session_id(pid):
    """The id of the session claude pid runs, from Claude Code's own record; "" without one"""
    conf = _environ(pid).get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    try:
        with open(os.path.join(conf, "sessions", f"{pid}.json")) as f:
            return str(json.load(f).get("sessionId") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def claude_pid(address, whose=None):
    """The claude process under a window: the one that is whose (its pid, or its session's id, as the caller knows it),
    else the only one (a background session's own process isn't under the window that shows it). Gone when there is
    none, or several and no saying which."""
    if isinstance(whose, int) and whose and not os.path.exists(f"/proc/{whose}"):
        raise Gone("The session has ended")     # another one in the same window mustn't get its words
    found = _claudes(address)
    if whose in found:
        return whose
    if len(found) > 1 and whose:
        found = [pid for pid in found if _session_id(pid) == whose] or found
    if len(found) != 1:
        raise Gone("Several sessions run in its window" if found else "Claude Code no longer runs in its window")
    return found[0]


def _environ(pid):
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            pairs = f.read().split(b"\0")
    except OSError:
        return {}
    return dict(p.decode(errors="replace").split("=", 1) for p in pairs if b"=" in p)


def kitty(target, *args, text=None):
    """`kitty @` to a window's kitty: its output, or None when it failed (remote control off, a kitty that has gone).
    Gone when it is there but didn't answer in time: the keyboard then would type past a line nobody could read.
    text goes in on stdin, never in argv, where any program could read it and an error would quote it."""
    try:
        p = subprocess.run(["kitty", "@", "--to", target.sock, args[0], "--match", f"id:{target.win}", *args[1:]],
                           capture_output=True, text=True, timeout=TIMEOUT,
                           **({"input": text} if text is not None else {"stdin": subprocess.DEVNULL}))
    except subprocess.TimeoutExpired:
        raise Gone("Its terminal didn't answer") from None
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def _ancestors(pid):
    """pid and its parents, up to init"""
    while pid > 1:
        yield pid
        try:
            with open(f"/proc/{pid}/stat") as f:
                stat = f.read()
        except OSError:
            return
        pid = int(stat[stat.rfind(")") + 2:].split()[1])


def owned(pid):
    """The kitty window claude pid runs in, or None when it isn't a kitty with remote control. Its environment names
    the window, but another terminal started from a kitty passes that kitty's on, and typing would land there: the
    window's own program has to be pid or a parent of it."""
    env = _environ(pid)
    target = Target(env.get("KITTY_LISTEN_ON", ""), env.get("KITTY_WINDOW_ID", ""))
    if not target.sock.startswith("unix:") or not target.win.isdigit():
        return None
    said = kitty(target, "ls")          # outside the try: its Gone is a ValueError too
    try:
        listed = json.loads(said or "[]")
    except ValueError:
        return None
    programs = {w.get("pid") for o in listed for tab in o.get("tabs", []) for w in tab.get("windows", [])
                if str(w.get("id")) == target.win}
    return target if programs & set(_ancestors(pid)) else None


def target(address, whose=None):
    """Where to type to the session in window address without its focus: a Target, None in a terminal that has no
    such way. Gone (claude_pid) when no session is there to type to."""
    return owned(claude_pid(address, whose))


def screen(target, extent="screen"):
    """The text of a kitty window with its styles, or None when it can't be read."""
    return kitty(target, "get-text", "--extent", extent, "--ansi")


def line(target):
    """The input line of the session in a kitty window, as parse() has it"""
    text = screen(target)
    found = parse(text) if text is not None else None
    if text is not None and found is None:
        # "screen" is what is scrolled into view: its end is only in all of it, when the user has scrolled back
        found = parse("\n".join((screen(target, "all") or "").rstrip().splitlines()[-END:]))
    return found


def _dims(params, dim):
    """Whether text is dim after a style escape with these parameters"""
    codes = (params or "0").split(";")
    while codes:
        code = codes.pop(0)
        if code in ("38", "48", "58"):      # a colour: its own numbers aren't styles
            del codes[:{"5": 2, "2": 4}.get(codes[0] if codes else "", 0)]
        elif code in ("", "0", "22"):
            dim = False
        elif code == "2":
            dim = True
    return dim


def plain(text):
    """A screen's text without its escapes. Claude Code's suggestion in the empty input line is left out with them: it
    is dim, but perhaps for its first letter (the cursor on it)."""
    lines, dim = [], False
    for line in text.splitlines():
        shown, solid, at = "", "", 0
        for m in ESCAPE.finditer(line):
            part, at = line[at:m.start()], m.end()
            shown, solid = shown + part, solid + ("" if dim else part)
            if style := STYLE.fullmatch(m[0]):
                dim = _dims(style[1], dim)
        shown, solid = shown + line[at:], solid + ("" if dim else line[at:])
        typed = solid.replace("\xa0", " ")[1:].strip()
        ghost = shown.startswith(PROMPT) and solid.startswith(PROMPT) and solid != shown and len(typed) <= 1
        lines.append(shown[0] if ghost else shown)
    return "\n".join(lines)


def parse(text):
    """A screen's text → the draft in its input box ("" when empty), or None when no box shows (a question's dialog,
    something else in the window). The last box on the screen is the one: the transcript above may quote one. In shell
    mode the draft begins with its !, so an empty line there isn't an empty one: what is sent to it would run."""
    lines = [l.rstrip() for l in plain(text).replace("\xa0", " ").splitlines()]
    for i in range(len(lines) - 1, 0, -1):
        top = lines[i - 1].strip()
        if SCROLLED.match(top):
            box = [CUT + lines[i].strip()]
        elif lines[i].startswith(PROMPT) and TOP.match(top):
            box = [lines[i].removeprefix(PROMPT[0])]
        else:
            continue
        for line in lines[i + 1:]:
            if RULE.match(line.strip().split(" ")[0]) or BELOW.match(line.strip()):
                return " ".join(b.strip() for b in box if b.strip())
            box.append(line)
        return None     # no bottom edge: not Claude Code's box
    return None


def draft(address, whose=None):
    """The draft in the input line of the session in window address: "" for none, None when it can't be read."""
    try:
        at = target(address, whose)
        return line(at) if at else None
    except Gone:
        return None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: claude_draft.py ADDRESS")
    d = draft(sys.argv[1])
    if d is None:
        sys.exit(2)
    print(d)
