"""A Steam game's launch options as text, and the FPS cap and MangoHud in them (#6044; games_settings.py reads and writes them).

Steam runs the line in a shell with the game in %command%'s place; a line without %command% is arguments for the game.
Steam has no setting of its own for a cap or for MangoHud, so both are words before %command%, where Steam's window shows
them too:
  DXVK_CONFIG, DXVK_FRAME_RATE, VKD3D_FRAME_RATE
                                      the cap for a Windows game: Proton's own Direct3D reads them, no MangoHud needed. All
                                      three, as DXVK 3 (Proton 11) dropped DXVK_FRAME_RATE for a line in its settings,
                                      which the DXVK of older Protons doesn't take; VKD3D is Direct3D 12's
  mangohud, MANGOHUD_CONFIG           the overlay, and the cap for a Linux game (fps_limit; no_display when only the cap
                                      is wanted). read_cfg keeps the user's own MangoHud.conf, which it would replace
Only those words are touched: whatever else the user has written stays as it is, in its place."""

import re

COMMAND = "%command%"
CAPS = ("DXVK_FRAME_RATE", "VKD3D_FRAME_RATE")
DXVK = ("dxgi.maxFrameRate", "d3d9.maxFrameRate")
# The settings that are lists, where the cap is one part and the others are the user's: (what separates them, our parts)
LISTS = {"DXVK_CONFIG": (";", re.compile(r"(dxgi|d3d9|dxvk)\.maxFrameRate\s*=")),
         "MANGOHUD_CONFIG": (",", re.compile(r"(fps_limit|no_display)(=|$)"))}
# A shell word, its quotes with it, and what ends a command: `a; b %command%` has the game in b
WORD = re.compile(r"""(?:[^\s"'\\;&|]|\\.|"(?:[^"\\]|\\.)*"|'[^']*')+|&&|\|\||[;&|]""", re.S)
ENDS = {";", "&", "&&", "|", "||"}
SET = re.compile(r"[A-Za-z_]\w*=", re.S)


# A command these begin isn't one that settings can be put in front of
SHELL = {"if", "then", "elif", "else", "while", "until", "do", "!", "{", "exec", "time"}
# A list's value that can be written again as it was: nothing in it the shell or a second pair of quotes would change
PLAIN = re.compile(r"""[^"'\\$`]*|"[^"'\\$`]*"|'[^"'\\$`]*'""")


def _check(words):
    """ValueError for a line that would no longer mean the same, or no longer run, with words put in it or taken out."""
    said = [w for _, _, w in words]
    after = {w: said[i + 1] if i + 1 < len(said) else "" for i, w in enumerate(said)}
    if (said and said[0] in SHELL or any("(" in w or ")" in w for w in said if not SET.match(w))
            or after.get("mangohud", "").startswith("-") or after.get("env", "") in ("-", "-i", "--ignore-environment")
            or any(sum(w.startswith(n + "=") for w in said) > 1 for n in LISTS)     # the shell takes the last one
            or any(not PLAIN.fullmatch(w.split("=", 1)[1]) for w in said if w.startswith(tuple(n + "=" for n in LISTS)))):
        raise ValueError("the launch options are more than Games can change safely: write it in them yourself")


def _before(line):
    """The words of the game's own command before %command%, as (start, end, word), and where %command% stands. None
    when it isn't a word of its own (inside quotes, or not there)."""
    words = []
    for m in WORD.finditer(line):
        if m[0] == COMMAND:
            return words, m.start()
        words = [] if m[0] in ENDS else words + [(m.start(), m.end(), m[0])]
    return None


def _config(words, name):
    """The parts of DXVK_CONFIG or MANGOHUD_CONFIG, [] without one."""
    value = next((w.split("=", 1)[1] for _, _, w in words if w.startswith(name + "=")), "")
    return [p.strip() for p in value.strip("\"'").split(LISTS[name][0]) if p.strip()]


def _number(text):
    m = re.match(r"[\"']?(\d+)", text)
    return int(m[1]) if m else 0


def _word(name, value):
    return f"{name}={value}" if re.fullmatch(r"[\w.,=+:/-]*", value) else f'{name}="{value}"'


def _hud(words):
    return any(w == "mangohud" or re.fullmatch(r"MANGOHUD=[\"']?1[\"']?", w) for _, _, w in words)


def read(line):
    """{"fps": the cap or 0, "mangohud": whether its overlay shows}."""
    found = _before(line)
    words = found[0] if found else []
    config, hud = _config(words, "MANGOHUD_CONFIG"), _hud(words)
    fps = next((n for _, _, w in words if w.startswith(tuple(c + "=" for c in CAPS)) and (n := _number(w.split("=", 1)[1]))), 0)
    caps = [p for p in _config(words, "DXVK_CONFIG") if LISTS["DXVK_CONFIG"][1].match(p)]
    if hud:
        caps += [p for p in config if p.startswith("fps_limit=")]
    fps = fps or next((n for p in caps if (n := _number(p.split("=", 1)[1].strip()))), 0)
    return {"fps": fps, "mangohud": hud and "no_display" not in config and "no_display=1" not in config}


def _ours(word):
    return word == "mangohud" or word.startswith(tuple(n + "=" for n in ("MANGOHUD", *LISTS, *CAPS)))


def write(line, fps, mangohud, windows):
    """The line with this cap (0: none) and overlay; windows: the game runs under Proton. A cap is written whole again even
    when the line has it, as it may be in a way this game's Proton doesn't hear. ValueError when %command% is where words
    can't be put before it, or the line is one that can't be changed safely (_check)."""
    if not fps and read(line) == {"fps": 0, "mangohud": mangohud}:
        return line
    if COMMAND not in line:
        line = f"{COMMAND} {line.strip()}".strip()
    found = _before(line)
    if not found:
        raise ValueError("the launch options have %command% inside quotes: change them there")
    words, at = found
    _check(words)
    # The user's own parts of the two lists stay in them
    lists = {n: [p for p in _config(words, n) if not ours.match(p)] for n, (_, ours) in LISTS.items()}
    limit = fps and not windows
    if limit:
        hud = lists["MANGOHUD_CONFIG"] or ["read_cfg"]      # a list the user wrote was in the place of the file already
        lists["MANGOHUD_CONFIG"] = hud + [f"fps_limit={fps}"] + ["no_display"] * (not mangohud)
    elif fps:
        lists["DXVK_CONFIG"] += [f"{d}={fps}" for d in DXVK]
    env = [f"{c}={fps}" for c in CAPS] if fps and windows else []
    if lists["DXVK_CONFIG"]:
        env.insert(0, 'DXVK_CONFIG="' + ";".join(lists["DXVK_CONFIG"]) + '"')
    if lists["MANGOHUD_CONFIG"] not in ([], ["read_cfg"]):
        env.append(_word("MANGOHUD_CONFIG", ",".join(lists["MANGOHUD_CONFIG"])))
    # Without our words, then ours in their places: the settings before the command's first word, mangohud before the game
    start = words[0][0] if words else at
    kept, end = "", start
    for a, b, word in words:
        if _ours(word):
            kept += line[end:a]
            end = b + len(line[b:]) - len(line[b:].lstrip())
    kept += line[end:at]
    new = line[:start] + "".join(e + " " for e in env) + kept + ("mangohud " if mangohud or limit else "") + line[at:]
    # Only %command% left before the arguments: Steam reads the same without it
    if new.startswith(COMMAND) and (new == COMMAND or new[len(COMMAND)] == " "):
        rest = new[len(COMMAND):].strip()
        new = rest if not re.search(r"[;&|]", rest) else new
    return new

