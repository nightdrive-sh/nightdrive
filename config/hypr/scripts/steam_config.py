"""Changes values in Steam's own settings files (config.vdf, localconfig.vdf: KeyValues text), for games_settings.py and
games_notices.py (#6044, #5940).

Steam has these files in memory while it runs, and writes them over every few minutes and as it quits: a change made
meanwhile would be lost. So write() does nothing while Steam runs, and looks again just before the new file takes the
old one's place. Only the text of the value asked for changes; the rest is read back and must be as it was. The first
write leaves a copy beside the file (NAME.before-nightdrive), and each later one the file before it (NAME.nightdrive-last):
beside it, as these files may hold what logs Steam in, which has no business in another folder."""

import os
import re
import shutil

import games_library

TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])', re.S)
FIRST, LAST = ".before-nightdrive", ".nightdrive-last"


class Busy(Exception):
    """Steam runs, or has just written the file: try again later."""


class Unknown(Exception):
    """The file isn't as Steam is known to write it."""


def escape(text):
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")


def unescape(text):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), text, flags=re.S)


def get(tree, path):
    """The value or block at path in parse_vdf()'s dicts, None without one. Steam's keys are the same in any case, and it
    has written both "Apps" and "apps"."""
    for key in path:
        if not isinstance(tree, dict):
            return None
        tree = next((v for k, v in tree.items() if k.lower() == key.lower()), None)
    return tree


def _scan(text):
    """Every key as (path, where its line begins, where its value begins, where it ends, is it a block); a block's value
    begins after its {, and ends at its }."""
    out, stack, key = [], [], None
    for m in TOKEN.finditer(text):
        if m[2] == "{":
            if key is None:
                raise Unknown("a block without a name")
            stack.append((key[0], key[1], m.end()))
            key = None
        elif m[2] == "}":
            if key is not None or not stack:
                raise Unknown("a } too many")
            name, start, begins = stack.pop()
            out.append(([s[0] for s in stack] + [name], start, begins, m.start(), True))
        elif key is None:
            key = (m[1], m.start())
        else:
            out.append(([s[0] for s in stack] + [key[0]], key[1], m.start(), m.end(), False))
            key = None
    if stack or key is not None:
        raise Unknown("cut short")
    return out


def whole(text):
    """Whether the text is a whole file of Steam's, not one cut short by a crash: what isn't in it then tells nothing."""
    try:
        return bool(_scan(text))
    except Unknown:
        return False


def _find(entries, path):
    want = [p.lower() for p in path]
    return next((e for e in entries if [p.lower() for p in e[0]] == want), None)


def put(text, path, value):
    """The text with path set to value: a string, or None to take it away. Blocks missing on the way are made."""
    entries = _scan(text)
    found = _find(entries, path)
    eol = "\r\n" if "\r\n" in text else "\n"
    if value is None:
        if not found:
            return text
        end = found[3] + (1 if found[4] else 0)
        line = text.rfind("\n", 0, found[1]) + 1
        after = re.compile(r"[ \t]*\r?\n?").match(text, end).end()
        return text[:line] + text[after:]
    if found:
        if found[4]:
            raise Unknown(f"{path[-1]} is a block")
        return text[:found[2]] + f'"{escape(value)}"' + text[found[3]:]
    for depth in range(len(path) - 1, 0, -1):
        block = _find(entries, path[:depth])
        if block and not block[4]:
            raise Unknown(f"{path[depth - 1]} isn't a block")
        if block:
            break
    else:
        raise Unknown(f"no {path[0]}")
    names, new = path[depth:], ""
    for i, name in enumerate(names[:-1]):
        tabs = "\t" * (depth + i)
        new += f'{tabs}"{escape(name)}"{eol}{tabs}{{{eol}'
    new += "\t" * (len(path) - 1) + f'"{escape(names[-1])}"\t\t"{escape(value)}"{eol}'
    for i in range(len(names) - 2, -1, -1):
        new += "\t" * (depth + i) + "}" + eol
    # Before the block's }, on a line of its own
    at = text.rfind("\n", 0, block[3]) + 1
    if text[at:block[3]].strip():
        raise Unknown("a } not on a line of its own")
    return text[:at] + new + text[at:]


def _put_tree(tree, path, value):
    """The same change in parse_vdf()'s dicts: what the new text must read as."""
    key = next((k for k in tree if k.lower() == path[0].lower()), path[0])
    if len(path) == 1:
        if value is None:
            tree.pop(key, None)
        else:
            tree[key] = escape(value)
    elif key in tree or value is not None:
        _put_tree(tree.setdefault(key, {}), path[1:], value)


def edited(text, changes):
    """The text with changes ([(path, value)]) made, everything else in it as it was; Unknown otherwise."""
    want = games_library.parse_vdf(text)
    new = text
    for path, value in changes:
        new = put(new, path, value)
        _put_tree(want, path, value)
    if games_library.parse_vdf(new) != want:
        raise Unknown("it doesn't read back as it should")
    return new


def write(path, change, runs):
    """Writes change(text) over the file; False when it is the same text. runs(): whether Steam runs."""
    path = os.path.realpath(path)
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        stat, text = os.fstat(f.fileno()), f.read()
    new = change(text)
    if new == text:
        return False
    if runs():
        raise Busy()
    first, tmp = path + FIRST, f"{path}.{os.getpid()}.tmp"
    try:
        # Private from the start: chmod after the copy would leave a moment open
        with open(tmp, "w", encoding="utf-8", errors="surrogateescape", newline="",
                  opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        for copy in [first] * (not os.path.exists(first)) + [path + LAST]:
            part = f"{copy}.{os.getpid()}.tmp"
            shutil.copy2(path, part)
            os.chmod(part, 0o600)
            os.replace(part, copy)
        now = os.stat(path)
        if (now.st_mtime_ns, now.st_size) != (stat.st_mtime_ns, stat.st_size) or runs():
            raise Busy()            # Steam has just been there
        os.chmod(tmp, stat.st_mode & 0o777)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return True
