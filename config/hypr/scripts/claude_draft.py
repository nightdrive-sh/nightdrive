"""What a running Claude Code session has in its input line, read from its terminal's screen (#3811): a message typed
into its window (schedule --to, a rule's --claude --to, Companion's send) is pasted after whatever is there, and its
Enter would send both, so a draft of the user's is waited for or refused instead.

The screen is read with kitty's remote control (`kitty @ get-text`), which Nightdrive's kitty.conf turns on for its
own socket (allow_remote_control socket-only, listen_on in $XDG_RUNTIME_DIR). The session's claude process has the
socket and its window's id in its environment (KITTY_LISTEN_ON, KITTY_WINDOW_ID), so no terminal is guessed at. In
another terminal, or a kitty started before that config, the line can't be read: None, and the caller decides.

Claude Code draws its input as a box between two rules (─), its first line starting with ❯:

    ────────────────
    ❯ half written thought
      second line
    ────────────────

    python3 claude_draft.py ADDRESS   prints the draft (exit 0), nothing for an empty line, exit 2 when unknown
"""
import json, os, re, subprocess, sys

PROMPT = "❯"
RULE = re.compile(r"^─{8,}$")       # the box's top and bottom edges (the bottom one may have a label after them)
TIMEOUT = 5                          # seconds for hyprctl and kitty to answer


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


def claude_pid(address):
    """The claude process under a window (its terminal's pid, from hyprctl), or None."""
    try:
        clients = json.loads(subprocess.run(["hyprctl", "-j", "clients"], capture_output=True, text=True,
                                            timeout=TIMEOUT).stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    root = next((c.get("pid") for c in clients if c.get("address") == address), None)
    if not root:
        return None
    kids, todo = _children(), [root]
    while todo:                              # breadth first: the terminal's own claude before a claude it started
        pid = todo.pop(0)
        if pid != root and _comm(pid) == "claude":
            return pid
        todo += kids.get(pid, [])
    return None


def _environ(pid):
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            pairs = f.read().split(b"\0")
    except OSError:
        return {}
    return dict(p.decode(errors="replace").split("=", 1) for p in pairs if b"=" in p)


def screen(pid):
    """The text of the kitty window claude pid runs in, or None when it isn't a kitty with remote control."""
    env = _environ(pid)
    sock, win = env.get("KITTY_LISTEN_ON", ""), env.get("KITTY_WINDOW_ID", "")
    if not sock.startswith("unix:") or not win.isdigit():
        return None
    try:
        p = subprocess.run(["kitty", "@", "--to", sock, "get-text", "--match", f"id:{win}", "--extent", "screen"],
                           capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


def parse(text):
    """A screen's text → the draft in its input box ("" when empty), or None when no box shows (a question's dialog,
    something else in the window). The last box on the screen is the one: the transcript above may quote one."""
    lines = [l.rstrip() for l in text.replace(" ", " ").splitlines()]
    for i in range(len(lines) - 1, 0, -1):
        if not lines[i].startswith(PROMPT) or not RULE.match(lines[i - 1].strip()):
            continue
        box = [lines[i][len(PROMPT):]]
        for line in lines[i + 1:]:
            if RULE.match(line.strip().split(" ")[0] if line.strip() else ""):
                return " ".join(b.strip() for b in box if b.strip())
            box.append(line)
        return None     # no bottom edge: not Claude Code's box
    return None


def draft(address):
    """The draft in the input line of the session in window address: "" for none, None when it can't be read."""
    pid = claude_pid(address)
    text = screen(pid) if pid else None
    return parse(text) if text is not None else None


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: claude_draft.py ADDRESS")
    d = draft(sys.argv[1])
    if d is None:
        sys.exit(2)
    print(d)
