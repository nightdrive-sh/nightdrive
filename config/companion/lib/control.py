"""What the companion does on the desktop: types into a session or the window with the keyboard, stops a session, brings
a window up, starts a new session, and runs the six action slots (protocol.md › Sessions, Actions).

A session in kitty gets its words over kitty's remote control (kittysend.py, #6090). Any other window is typed into the
way Send to Claude pasted (hypr/scripts/claude-send-paste, gone in #4441): the text on the clipboard, Shift+Insert in the
window, and the clipboard's old content back after the terminal has read it, as a password still if it was one. That
needs the keyboard, which a locked screen has for itself, and the screensaver until it is ended.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata

import kittysend
from kittysend import MAYBE, Unsure, claude_draft      # hypr/scripts: the session's input line and its terminal

HOME = os.path.expanduser("~")
SCRIPTS = f"{HOME}/.config/hypr/scripts"
SCREENSAVER = f"{HOME}/.config/screensaver"
SAVERS = {f"nightdrive-{face}" for face in ("synthwave", "rain", "clock")}      # its layers (SaverShell.qml)
CONFIG = f"{HOME}/.config/nightdrive/companion.json"
# The demo's slots: never the real file, whose commands run (the demo is on a port a browser here can reach)
DEMO_CONFIG = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "nightdrive",
                           "companion-demo.json")
SLOTS = 6
FOCUS_WAIT = 0.25       # seconds for a window brought up to get the keyboard
FOCUS_TRIES = 6         # FOCUS_WAITs before giving up: the keys would go to another window
SAVER_WAIT = 3.0        # seconds for the screensaver to go once ended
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
    """Hyprland's dispatch, or ValueError: it answers "ok", else what is wrong, with exit code 0 for a window gone (#6090)"""
    said = subprocess.run(["hyprctl", "dispatch", dispatch], capture_output=True, text=True, timeout=5).stdout.strip()
    if said != "ok":
        raise ValueError("Its window is closed" if "window not found" in said else "Hyprland didn't do it")


def _key(key, mods="", addr=None):
    """A key to the window with the keyboard, or to addr's: then to no other, wherever the keyboard has gone since"""
    window = f', window = "address:{addr}"' if addr else ""
    _hypr(f'hl.dsp.send_shortcut({{ mods = "{mods}", key = "{key}"{window} }})')


def _hypr_json(what):
    try:
        return json.loads(subprocess.run(["hyprctl", "-j", what], capture_output=True, timeout=5).stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def _saver_up():
    return any(layer.get("namespace") in SAVERS for screen in _hypr_json("layers").values()
               for level in screen.get("levels", {}).values() for layer in level)


def free_keyboard():
    """Nothing over the windows has the keyboard, or ValueError. The screensaver is ended, as a key would end it: a
    paste went to it and was lost, with the window still the active one to Hyprland (#6090)."""
    if _hypr_json("locked").get("locked"):
        raise ValueError("The computer is locked, and this window can't be typed into then: nothing was sent")
    if not _saver_up():
        return
    subprocess.run([f"{SCREENSAVER}/stop"], capture_output=True, timeout=5)
    end = time.monotonic() + SAVER_WAIT
    while _saver_up():
        if time.monotonic() > end:
            raise ValueError("The screensaver didn't go: nothing was sent")
        time.sleep(0.1)


def focus(addr):
    if not re.fullmatch(r"0x[0-9a-f]+", addr):
        raise ValueError("Not a window")
    _hypr(f'hl.dsp.focus({{ window = "address:{addr}" }})')


def bring_up(addr):
    """Its window has the keyboard, or ValueError: what follows (a paste, Esc) must not reach another window."""
    focus(addr)
    for _ in range(FOCUS_TRIES):
        time.sleep(FOCUS_WAIT)
        if _hypr_json("activewindow").get("address") == addr:
            return
    raise ValueError("Its window didn't get the keyboard: nothing was sent")


def close_window(addr):
    """Closes a session's window, as ⌘W would: the terminal goes and Claude Code with it, its conversation kept."""
    if not re.fullmatch(r"0x[0-9a-f]+", addr):
        raise ValueError("Not a window")
    _hypr(f'hl.dsp.window.close({{ window = "address:{addr}" }})')


def clean(text):
    """No control codes (an escape could end the terminal's bracketed paste, a carriage return send the prompt), and
    dictation's line breaks as spaces: one prompt, sent only by submit. Its letters composed (ä as one) and no byte
    order mark, as Claude Code makes them: its input line is compared with the words (kittysend.py)."""
    text = unicodedata.normalize("NFC", text).replace("\ufeff", "")
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text)
    return re.sub(r"\s*\n\s*", " ", text).strip()[:MAX_TEXT]


def type_text(addr, text, submit, whose=None, again=None):
    """text into a session's window (addr; whose: its claude's pid or its session's id, when known), or the one with the keyboard (None).
    How it went: "taken" when it was seen to get there (kitty), "typed" when it can't be seen. ValueError says why not;
    Unsure that the words left before it stopped. Given back as again, the same message isn't typed twice."""
    text = clean(text)
    if not text:
        raise ValueError("Nothing to send")
    with _typing:
        at = _terminal(addr, whose) if addr else None
        if at:
            kittysend.send(at, text, submit, again)
            return "taken"
        if again:       # its line can't be read to see
            raise Unsure(MAYBE, final=True)
        _paste(addr, text, submit)
        return "typed"


def _terminal(addr, whose):
    """The session's kitty (claude_draft.Target), None when its window takes only the keyboard"""
    try:
        return claude_draft.target(addr, whose)
    except claude_draft.Gone as e:
        raise ValueError(f"{e}: nothing was sent") from None


def _paste(addr, text, submit):
    free_keyboard()
    if addr:
        bring_up(addr)
    elif app_field() and _wtype(text):
        return      # typed into the app's own field (Tasks' PM, a task's Claude), as dictation types: no Enter, no clipboard
    old = _clipboard()
    try:
        if subprocess.run(["wl-copy", "--sensitive"], input=text.encode(), timeout=5).returncode:
            # pasted anyway, what was copied before would go, a password perhaps
            raise ValueError("The clipboard didn't take the words: nothing was sent")
        pasted = False
        try:
            _key("Insert", "SHIFT", addr)
            pasted = True
            if submit:
                time.sleep(0.15)
                _key("Return", addr=addr)
        except (ValueError, OSError, subprocess.SubprocessError) as e:
            if isinstance(e, ValueError) and not pasted:        # refused: it never went
                raise ValueError(f"{e}: nothing was sent") from None
            raise Unsure("Hyprland didn't press the keys: look at its window on the computer", final=True) from None
        time.sleep(RESTORE_DELAY)
    finally:
        _restore(old)


def _restore(old):
    """The clipboard as it was. A failure is only that: the words have gone, and an error would have them sent again"""
    try:
        _copy_back(old)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"companion: the clipboard wasn't put back: {type(e).__name__}", flush=True)


def _copy_back(old):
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


def stop(addr, pid=None):
    with _typing:
        at = _terminal(addr, pid)
        if at:
            return kittysend.key(at, "escape")
        free_keyboard()
        bring_up(addr)
        _key("Escape", addr=addr)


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
