"""testwin keys' key names (#4160, #4260): "ctrl+shift+s" as send_shortcut's {mods, key}, refused here when Hyprland
couldn't send it.

Hyprland finds a key by xkb_keysym_from_name (case-insensitive) and then the keycode whose unshifted symbol it is
(keybinds/Resolver.cpp). A name xkb doesn't know ("?", "nosuchkey") is NoSymbol, which matches some empty keycode:
Hyprland "sends" that, and the window gets a key that isn't one. So such a name never goes to Hyprland. A name xkb knows
but the layout has only under a modifier (question, slash on a Finnish one) Hyprland doesn't find, and in test-keys.lua's
timer that failure became a "Runtime error in lua" on the user's screen: test-keys.lua asks Hyprland first, before the
timer, where a failure is only an answer (KeyRefused below says what to do)."""

import ctypes
import json
import ctypes.util

MODS = {"ctrl": "CTRL", "control": "CTRL", "shift": "SHIFT", "alt": "ALT", "opt": "ALT", "option": "ALT",
        "super": "SUPER", "cmd": "SUPER", "win": "SUPER", "meta": "SUPER"}
CASE_INSENSITIVE = 1   # XKB_KEYSYM_CASE_INSENSITIVE, as Hyprland looks a name up
NAME_MAX = 64


class KeyRefused(ValueError):
    """A key testwin won't send, with why and what to send instead."""


def _xkb():
    path = ctypes.util.find_library("xkbcommon")
    if not path:
        return None
    lib = ctypes.CDLL(path)
    lib.xkb_keysym_from_name.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.xkb_keysym_from_name.restype = ctypes.c_uint32
    lib.xkb_utf32_to_keysym.argtypes = [ctypes.c_uint32]
    lib.xkb_utf32_to_keysym.restype = ctypes.c_uint32
    lib.xkb_keysym_get_name.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t]
    lib.xkb_keysym_get_name.restype = ctypes.c_int
    return lib


_lib = None


def xkb():
    """libxkbcommon (Hyprland's own, so on every desktop), or None."""
    global _lib
    if _lib is None:
        _lib = _xkb() or False
    return _lib or None


def keysym(name):
    """name's keysym as Hyprland finds it, 0 when xkb knows no such name; None without libxkbcommon."""
    lib = xkb()
    return lib.xkb_keysym_from_name(name.encode(), CASE_INSENSITIVE) if lib else None


def name_of(char):
    """A typed character's xkb name ("?" → "question"), or None."""
    lib = xkb()
    if not lib or len(char) != 1:
        return None
    sym = lib.xkb_utf32_to_keysym(ord(char))
    buf = ctypes.create_string_buffer(NAME_MAX)
    return buf.value.decode() if sym and lib.xkb_keysym_get_name(sym, buf, NAME_MAX) > 0 else None


def is_code(key):
    """A keycode as Hyprland takes it: a number over 9 (0–9 are the digits' keys) or code:N."""
    return (key.isdigit() and int(key) > 9) or (key.startswith("code:") and key[5:].isdigit())


def check_key(key):
    """key itself, or KeyRefused when Hyprland would send no real key for it."""
    if is_code(key):
        return key
    sym = keysym(key)
    if sym is None:
        raise KeyRefused("can't check key names without libxkbcommon")
    if sym == 0:
        named = name_of(key)
        hint = (f" (its xkb name is {named}; where the layout has it shifted, send that key: shift+plus for "
                "question on a Finnish one)") if named and named != key else \
            " (xkb key names: a, Return, Escape, Left, F2, plus, question)"
        raise KeyRefused(f"not a key name: {key}{hint}")
    return key


def chord(text):
    """"ctrl+shift+s" as send_shortcut's {mods, key}: the modifiers before the last +, the key an xkb name."""
    *mods, key = text.split("+") if text != "+" else ["plus"]
    if not key or any(m.lower() not in MODS for m in mods):
        raise KeyRefused(f"not a key: {text} (a, Return, ctrl+s, shift+Tab; modifiers: {', '.join(sorted(set(MODS)))})")
    return {"mods": " ".join(MODS[m.lower()] for m in mods), "key": check_key(key)}


def refused(key):
    """test-keys.lua's "no key KEY": Hyprland knows the name but no key gives it unshifted on the layout."""
    return (f"no key gives {key} by itself on the keyboard layout: send the key it's typed with and its modifier, "
            "as you type it (shift+plus for question on a Finnish layout)")


def lua(value):
    """A Python bool, str, list or dict as a Lua literal: JSON's string escapes are Lua's, but not its \\u (so the text
    stays as it is) nor its lists and objects."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "{ " + ", ".join(lua(v) for v in value) + " }"
    return "{ " + ", ".join(f"{k} = {lua(v)}" for k, v in value.items()) + " }"


def quiet_keys(path, pid):
    """Whether the test window's program (pid) keeps its keys' focus without being active: kit/AppTestKeys.qml wrote
    its pid to path (NAME.quiet, #4266). Then its keys need no focus moved."""
    try:
        with open(path) as f:
            return bool(pid) and pid > 0 and int(f.read().strip()) == pid
    except (OSError, ValueError):
        return False
