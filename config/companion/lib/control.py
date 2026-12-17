"""What the companion does on the desktop: types into a session or the window with the keyboard, stops a session, brings
a window up, starts a new session, and runs the six action slots (protocol.md › Sessions, Actions).

Typing goes the way Send to Claude pasted (hypr/scripts/claude-send-paste, gone in #4441): the text on the clipboard, Shift+Insert in
the window, and the clipboard's old content back after the terminal has read it, as a password still if it was one.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

HOME = os.path.expanduser("~")
SCRIPTS = f"{HOME}/.config/hypr/scripts"
CONFIG = f"{HOME}/.config/nightdrive/companion.json"
# The demo's slots: never the real file, whose commands run (the demo is on a port a browser here can reach)
DEMO_CONFIG = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "nightdrive",
                           "companion-demo.json")
SLOTS = 6
FOCUS_WAIT = 0.25       # seconds for a window brought up to get the keyboard
FOCUS_TRIES = 6         # FOCUS_WAITs before giving up: the keys would go to another window
RESTORE_DELAY = 0.8     # seconds before the clipboard gets its old text back: the terminal reads it when it pastes
MAX_TEXT = 8000         # characters a send takes
PASSWORD_HINT = "x-kde-passwordManagerHint"     # what `wl-copy --sensitive` offers beside the text
TEXT_TYPES = ("text/plain;charset=utf-8", "text/plain", "UTF8_STRING", "TEXT", "STRING")   # a text's types, best first
# One at a time: two sends at once would swap the clipboard and the window under each other
_typing = threading.Lock()

# The actions a slot can be without writing a command: id → (label, icon, argv)
PRESETS = {
    "lock": ("Lock", "lock", [f"{SCRIPTS}/power", "lock", "--by", "companion"]),   # a rule may hold it (#3753)
    "mic": ("Mute mic", "mic-off", ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"]),
    "dnd": ("Do not disturb", "bell-off", [f"{SCRIPTS}/dnd", "--by", "companion"]),   # a rule may hold it (#3759)
    "play": ("Play / pause", "play", [f"{SCRIPTS}/media", "play"]),
    "next": ("Next track", "skip-forward", [f"{SCRIPTS}/media", "next"]),
    "claude": ("New Claude", "bot", [f"{SCRIPTS}/terminal-or-claude"]),
}


def _detach(argv):
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def _hypr(dispatch):
    subprocess.run(["hyprctl", "dispatch", dispatch], capture_output=True, timeout=5)


def _key(key, mods=""):
    _hypr(f'hl.dsp.send_shortcut({{ mods = "{mods}", key = "{key}" }})')


def focus(addr):
    if not re.fullmatch(r"0x[0-9a-f]+", addr):
        raise ValueError("Not a window")
    _hypr(f'hl.dsp.focus({{ window = "address:{addr}" }})')


def bring_up(addr):
    """Its window has the keyboard, or ValueError: what follows (a paste, Esc) must not reach another window."""
    focus(addr)
    for _ in range(FOCUS_TRIES):
        time.sleep(FOCUS_WAIT)
        try:
            active = json.loads(subprocess.run(["hyprctl", "-j", "activewindow"], capture_output=True,
                                               timeout=5).stdout or "{}").get("address")
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
            active = None
        if active == addr:
            return
    raise ValueError("Its window didn't get the keyboard: nothing was sent")


def close_window(addr):
    """Closes a session's window, as ⌘W would: the terminal goes and Claude Code with it, its conversation kept."""
    if not re.fullmatch(r"0x[0-9a-f]+", addr):
        raise ValueError("Not a window")
    _hypr(f'hl.dsp.window.close({{ window = "address:{addr}" }})')


def clean(text):
    """No control codes (an escape could end the terminal's bracketed paste, a carriage return send the prompt), and
    dictation's line breaks as spaces: one prompt, sent only by submit."""
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    return re.sub(r"\s*\n\s*", " ", text).strip()[:MAX_TEXT]


def type_text(addr, text, submit):
    text = clean(text)
    if not text:
        raise ValueError("Nothing to send")
    if addr and submit and draft(addr):
        # pasted after the user's half-written words, Enter would send them too (#3811); typing without Enter is
        # meant to go on from them, so only a send is refused
        raise ValueError("Its input line has a draft in it: nothing was sent")
    with _typing:
        _paste(addr, text, submit)


def draft(addr):
    """The draft in a session window's input line ("" for none or when it can't be read: hypr/scripts/claude_draft.py)."""
    scripts = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../hypr/scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import claude_draft   # noqa: E402
    return claude_draft.draft(addr) or ""


def _paste(addr, text, submit):
    if addr:
        bring_up(addr)
    elif app_field() and _wtype(text):
        return      # typed into the app's own field (Tasks' PM, a task's Claude), as dictation types: no Enter, no clipboard
    old = _clipboard()
    subprocess.run(["wl-copy", "--sensitive"], input=text.encode(), timeout=5)
    _key("Insert", "SHIFT")
    if submit:
        time.sleep(0.15)
        _key("Return")
    time.sleep(RESTORE_DELAY)
    if old is not None:
        data, mime, sensitive = old
        # a password copied with --sensitive (PasswordLevels, ClipCopy) goes back so too: else cliphist, which skips
        # only that, kept it on disk (#4779)
        typed = [] if mime in TEXT_TYPES else ["--type", mime]     # plain wl-copy offers text under all its names
        subprocess.run(["wl-copy"] + typed + (["--sensitive"] if sensitive else []), input=data, timeout=5)
    else:
        subprocess.run(["wl-copy", "--clear"], timeout=5)


def _clipboard():
    """The clipboard as it was: (bytes, its type, whether it was offered as a password), or None when empty or unread.
    Text when it offers any, else its first type: a picture copied stays one rather than cleared (#4779)."""
    try:
        listed = subprocess.run(["wl-paste", "--list-types"], capture_output=True, timeout=2)
        if listed.returncode != 0:
            return None
        types = [t for t in listed.stdout.decode(errors="replace").splitlines() if t.strip()]
        sensitive = PASSWORD_HINT in types
        offered = [t for t in types if t != PASSWORD_HINT]
        # plain text first; then a picture before other text: a browser's Copy Image offers text/html beside it, and
        # wl-copy gives back only the one type
        mime = next((t for t in TEXT_TYPES if t in offered), None) or next(
            (t for t in offered if t.startswith("image/")), None) or (offered[0] if offered else None)
        if not mime:
            return None
        got = subprocess.run(["wl-paste", "--no-newline", "--type", mime], capture_output=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    return (got.stdout, mime, sensitive) if got.returncode == 0 else None


def app_field():
    """Into the window in front: one of Nightdrive's apps gives its dictation field the keys first when none of its text
    fields has them (`dictate field`, kit/AppDictation.qml, #4221), so the words land in Tasks' PM or task field rather
    than as keys in its list. The field's name ("pm", "task") when it did; "" for none, a field already in use or any
    failure, and the paste goes on as before."""
    try:
        said = subprocess.run([f"{SCRIPTS}/dictate", "field"], capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return "" if said in ("", "typing") else said


def _wtype(text):
    """The words typed as keys (wtype, as dictation's), True once typed: a Qt app's field takes them as it takes the
    keyboard, where a paste needs its clipboard reading to work."""
    try:
        return subprocess.run(["wtype", "--", text], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def stop(addr):
    with _typing:
        bring_up(addr)
        _key("Escape")


def new_session(text):
    text = clean(text or "")
    _detach([f"{SCRIPTS}/terminal-or-claude", "--", text] if text else [f"{SCRIPTS}/terminal-or-claude"])


# The slots

def presets():
    return [{"id": k, "label": v[0], "icon": v[1]} for k, v in PRESETS.items()]


def load_actions(config):
    try:
        with open(config) as f:
            slots = json.load(f).get("actions", [])
    except (OSError, ValueError):
        slots = []
    slots = [s if isinstance(s, dict) else None for s in slots[:SLOTS]]
    return slots + [None] * (SLOTS - len(slots))


def public_actions(config):
    """The slots as the page shows them: a preset's label and icon filled in, a command not sent back."""
    out = []
    for s in load_actions(config):
        if s and s.get("preset") in PRESETS:
            label, icon, _ = PRESETS[s["preset"]]
            out.append({"label": label, "icon": icon, "preset": s["preset"]})
        elif s and s.get("command"):
            out.append({"label": s.get("label") or "Action", "icon": s.get("icon") or "zap", "custom": True})
        else:
            out.append(None)
    return out


def set_action(n, slot, config):
    if not 0 <= n < SLOTS:
        raise ValueError("No such slot")
    if slot is not None:
        if slot.get("preset"):
            if slot["preset"] not in PRESETS:
                raise ValueError("No such preset")
            slot = {"preset": slot["preset"]}
        elif str(slot.get("command", "")).strip():
            slot = {"label": str(slot.get("label") or "Action")[:40], "icon": str(slot.get("icon") or "zap")[:40],
                    "command": str(slot["command"])}
        else:
            raise ValueError("A slot needs a preset or a command")
    slots = load_actions(config)
    slots[n] = slot
    os.makedirs(os.path.dirname(config), exist_ok=True)
    try:
        with open(config) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data["actions"] = slots
    tmp = config + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, config)


def run_action(n, config):
    slot = load_actions(config)[n] if 0 <= n < SLOTS else None
    if not slot:
        raise ValueError("The slot is empty")
    if slot.get("preset") in PRESETS:
        _detach(PRESETS[slot["preset"]][2])
    else:
        _detach(["bash", "-c", slot["command"]])
