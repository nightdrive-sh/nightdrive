#!/usr/bin/env python3
"""An account's signature in ~/.config/nightmail/account.conf, read and written (`nightmail signature`, Settings ⌘,).

    signature.py [ACCOUNT] [--json]          the signature's text (every account's without ACCOUNT)
    signature.py ACCOUNT --set TEXT [--json] write it ("-" reads TEXT from stdin; "" removes it)

The text is the signature without its "-- " separator line, which Mail adds when it signs (compose.signature): a
separator typed or kept in the file is taken off here, so it is never doubled. The file is edited line by line rather
than written out by configparser, which would drop its comments and reorder nothing but lose everything else the user
wrote: only the section's `signature` and its indented further lines change, and the file is replaced atomically, with
its mode kept (it names a password command).
"""

import json
import os
import re
import sys
import tempfile

import compose

KEY = re.compile(r"^signature\s*[=:]", re.I)
SECTION = re.compile(r"^\[(?P<name>[^\]]+)\]")
INDENT = "  "


def text(acc):
    """The signature as the user writes it: without the separator line, "" if none."""
    lines = acc.get("signature", "").strip().split("\n")
    if lines and lines[0].rstrip() == "--":
        lines = lines[1:]
    return "\n".join(lines).strip()


def clean(t):
    """The text to store: no separator line, no trailing spaces, no blank lines around it."""
    lines = [line.rstrip() for line in t.replace("\r\n", "\n").strip("\n").split("\n")]
    if lines and lines[0] == "--":
        lines = lines[1:]
    out = "\n".join(lines).strip("\n")
    # configparser reads a line starting with # or ; as a comment, even inside a value: it would vanish
    bad = [line for line in out.split("\n") if line.lstrip().startswith(("#", ";"))]
    if bad:
        raise ValueError(f"A signature's line can't start with # or ; (account.conf would read it as a comment): {bad[0]}")
    return out


def value_end(lines, i):
    """The line after the value that starts at line i: its indented lines, and blank ones between them."""
    end = j = i + 1
    while j < len(lines):
        line = lines[j]
        if line.strip() == "":
            j += 1
            continue
        if line[0] in " \t" and not line.lstrip().startswith(("#", ";")):
            end = j = j + 1
            continue
        break
    return end


def edited(lines, section, sig):
    """The file's lines with the section's signature replaced by sig (removed when "")."""
    start = next(i for i, line in enumerate(lines) if (m := SECTION.match(line)) and m["name"].strip() == section)
    stop = next((i for i in range(start + 1, len(lines)) if SECTION.match(lines[i])), len(lines))
    new = []
    if sig:
        first, *rest = sig.split("\n")
        new = [f"signature = {first}"] + [INDENT + line if line else "" for line in rest]
    for i in range(start + 1, stop):
        if KEY.match(lines[i]):
            return lines[:i] + new + lines[value_end(lines, i):]
    # None yet: after the section's last line that isn't blank, before the gap to the next section
    at = stop
    while at > start + 1 and lines[at - 1].strip() == "":
        at -= 1
    return lines[:at] + new + lines[at:]


def write_atomic(path, data):
    path = os.path.realpath(path)        # a linked account.conf stays a link
    mode = os.stat(path).st_mode & 0o7777
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".account.conf.")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def set_signature(aid, t):
    accs = compose.accounts()
    if aid not in accs:
        raise KeyError(f"No account {aid}: " + ", ".join(accs))
    sig = clean(t)
    with open(compose.CONFIG) as fh:
        data = fh.read()
    lines = edited(data.split("\n"), accs[aid].name, sig)
    write_atomic(compose.CONFIG, "\n".join(lines))
    return {"account": aid, "signature": text(compose.accounts()[aid])}


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    new = None
    if "--set" in argv:
        i = argv.index("--set")
        if i + 1 >= len(argv):
            raise SystemExit("--set needs the text (- reads it from stdin)")
        new = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
        if new == "-":
            new = sys.stdin.read()
    aid = argv[0] if argv else None
    try:
        if new is not None:
            if not aid:
                raise KeyError("--set needs the account")
            result = set_signature(aid, new)
        else:
            accs = compose.accounts()
            if aid and aid not in accs:
                raise KeyError(f"No account {aid}: " + ", ".join(accs))
            result = ({"account": aid, "signature": text(accs[aid])} if aid else
                      {"signatures": [{"account": k, "signature": text(a)} for k, a in accs.items()]})
    except (KeyError, ValueError, OSError) as e:
        msg = e.args[0] if isinstance(e, KeyError) else str(e)
        if as_json:
            print(json.dumps({"error": msg}))
        else:
            print(msg, file=sys.stderr)
        return 1
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    elif "signatures" in result:
        print("\n\n".join(f"[{s['account']}]\n{s['signature']}" for s in result["signatures"]))
    elif result["signature"]:
        print(result["signature"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
