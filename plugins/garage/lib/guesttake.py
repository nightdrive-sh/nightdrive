#!/usr/bin/env python3
"""A running VM's clipboard onto the host's (#3442), the way back of guestclip.py, for garage-ctl clip-from and clip-back
(lib/clip.sh):

    guesttake.py SOCKET VM [--if-changed] [--unshared] --sent FILE KEY
    guesttake.py SOCKET VM --stop

Text only, at most guestclip.py's MAX_BYTES, and not what a password manager in the guest marked as secret. --sent is
guestclip.py's file: what the two clipboards last had in common. --if-changed (the window lost the keyboard) is the
automatic one, which leaves the host's clipboard alone when
  - the text is the one they had in common ("same"): the host sent it itself, or it was taken already
  - the host's has changed since the window got the keyboard, or while this ran ("kept"): a screenshot taken meanwhile
    isn't in the guest, so it would be lost, while the guest's text is still there. That text counts as seen then, or it
    would come at the next leave instead. One that was emptied since (a password manager does) holds nothing to lose
By hand it always comes.

Through the guest agent, the ways guestclip.py has:
  exec   a shell script as root, with wl-paste as the desktop's user
  file   Nightdrive in the guest (config/hypr/scripts/vm-clipboard) writes each text copied there to BACK_FILE, after a
         line with its length and the stamp (CLIP_FILE's time) of the last host text it had put on its clipboard: one
         older than the host's last is from before it. The agent has to make that file, as only root writes in /run,
         and what it makes anyone in the guest can write and read. SELinux lets a confined agent read no file of the
         user's own. OFF in it tells the guest to write nothing there: --stop, when the VM's setting is turned off, and
         --unshared, taking by hand while it is off
What comes is the guest's word: it is checked here again (its size, that it is text).
"""
import base64
import importlib.util
import os
import socket
import subprocess
import sys
import time

# Seconds to wait for the guest's text in BACK_FILE: in one that was only now made, as the guest looks for it once a
# second; for the host's last text to be taken there first, as often; and for a newer one than what both have, as the
# window may be left right after a copy, before the guest has written it
READY_WAIT, APPLY_WAIT, COPY_WAIT = 2.5, 1.6, 0.6
LOOK = 0.1              # between looks at it, also at one caught half written
OFF = b"off\n"
NO_STAMP = b"0"         # nothing sent since the guest started
HEADER_MAX = 64
NO_TEXT, SECRET = 7, 8  # the guest script's exit codes, past guestclip.py's


def load_guestclip():
    # As guestclip.py loads monitor.py: -I leaves this folder out of sys.path
    spec = importlib.util.spec_from_file_location("guestclip", os.path.join(os.path.dirname(__file__), "guestclip.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gc = load_guestclip()

# As the desktop's user: the first of the text types on offer, one byte past the limit so that a longer text shows. Each
# wl-paste has a time limit, as the program that holds the clipboard may never answer
TAKE = r'''
types=$(timeout 2 wl-paste -l 2>/dev/null) || exit 7
printf "%s\n" "$types" | grep -qxF "SECRET_HINT" && exit 8
for t in TEXT_TYPES; do
  printf "%s\n" "$types" | grep -qxF "$t" || continue
  timeout 2 wl-paste -n -t "$t" 2>/dev/null | head -c LIMIT
  exit 0
done
exit 7
'''.replace("SECRET_HINT", gc.SECRET_HINT).replace("TEXT_TYPES", " ".join(f'"{t}"' for t in gc.TEXT_TYPES)) \
   .replace("LIMIT", str(gc.MAX_BYTES + 1))
TAKE_SCRIPT = gc.GUEST_DESKTOP + "as_user sh -c '" + TAKE + "'\n"


def nothing(vm):
    return gc.Refused(f"Nothing to take: {vm}'s clipboard has no new text")


def by_exec(agent):
    """The text, or None when the agent's programs can't become the user"""
    st = agent.run(TAKE_SCRIPT)
    code = st.get("exitcode")
    if code == gc.CONFINED:
        return None
    if code == NO_TEXT:
        raise nothing(agent.vm)
    if code == SECRET:
        raise gc.Refused(f"{agent.vm}'s clipboard holds a password (its password manager says so): not taken")
    if code != 0:
        raise gc.Refused(gc.exec_failure(agent.vm, st))
    return base64.b64decode(st.get("out-data", ""))


def read_file(agent, path):
    """A file's bytes, None when there is none (the only way opening it to read fails for root)"""
    try:
        h = agent.call("guest-file-open", {"path": path, "mode": "r"})
    except gc.Refused:
        return None
    body, limit = b"", HEADER_MAX + gc.MAX_BYTES + 1
    try:
        while len(body) < limit:
            r = agent.call("guest-file-read", {"handle": h, "count": limit})
            part = base64.b64decode(r.get("buf-b64", ""))
            body += part
            if r.get("eof") or not part:
                break
    finally:
        agent.call("guest-file-close", {"handle": h})
    return body


def parse_back(body, stamp):
    """The text in BACK_FILE: None while its length isn't what its first line says (half written), or when it is from
    before the host's last text (stamp)"""
    head, _, text = body.partition(b"\n")
    words = head.split()
    if len(words) != 3 or words[0] != gc.CLIP_HEADER or words[1] != str(len(text)).encode() or words[2] != stamp:
        return None
    return text


def last_stamp(agent):
    words = (read_file(agent, gc.CLIP_FILE) or b"").partition(b"\n")[0].split()
    return words[1] if len(words) == 2 and words[0] == gc.CLIP_HEADER else NO_STAMP


def by_file(agent, known, unshared):
    body, stamp = read_file(agent, gc.BACK_FILE), last_stamp(agent)
    start, made = time.monotonic(), body is None or body == OFF
    if made:
        agent.write(gc.BACK_FILE, b"")
    try:
        while True:
            text = parse_back(body or b"", stamp)
            if text is not None and not known(text):
                return text
            wait = READY_WAIT if made else APPLY_WAIT if text is None else COPY_WAIT
            if time.monotonic() - start > wait:
                break
            time.sleep(LOOK)
            body = read_file(agent, gc.BACK_FILE)
        if text is None:
            raise nothing(agent.vm)
        return text
    finally:
        if unshared:
            agent.write(gc.BACK_FILE, OFF)


def take(agent, known=lambda text: False, unshared=False):
    """known: whether a text is the one the two clipboards last had in common"""
    agent.sync()
    ways = gc.routes(agent.vm, gc.enabled_commands(agent.call("guest-info")))
    text = by_exec(agent) if "exec" in ways else None
    if text is None:
        if "file" not in ways:
            raise gc.Refused(gc.exec_failure(agent.vm, {"exitcode": gc.CONFINED}))
        text = by_file(agent, known, unshared)
    if not text:
        raise nothing(agent.vm)
    if len(text) > gc.MAX_BYTES:
        raise gc.Refused(f"The text on {agent.vm}'s clipboard is over {gc.MAX_BYTES // 1024} KB: not taken")
    try:
        # A NUL is in no text anyone copies, but in what isn't text
        if "\0" in text.decode("utf-8"):
            raise nothing(agent.vm)
    except UnicodeDecodeError:
        raise nothing(agent.vm)
    return text


def stop(agent):
    """No more of the guest's copies into BACK_FILE, if it has one"""
    agent.sync()
    if read_file(agent, gc.BACK_FILE) not in (None, OFF):
        agent.write(gc.BACK_FILE, OFF)


def changed_here(sent, key, mark):
    """Whether the host's clipboard (mark, gc.host_mark's) has something copied since the window got the keyboard, or may"""
    if mark == gc.UNKNOWN:
        return True
    try:
        with open(gc.mark_file(sent)) as f:
            was_key, _, was = f.read().rstrip("\n").partition(" ")
    except OSError:
        return False
    return mark != "" and was_key == key and was != mark


def to_host(text):
    """Onto the host's clipboard. As plain text whatever it looks like: wl-copy would guess a type from it. Its output
    goes nowhere, as it stays behind to serve the clipboard"""
    try:
        r = subprocess.run(["wl-copy", "-t", "text/plain"], input=text, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        r = None
    if r is None or r.returncode != 0:
        raise gc.Refused("The clipboard here didn't take the text (wl-copy failed)")


def to_host_if_unchanged(text, sent, key, mark):
    """The automatic one: what it says it did"""
    if gc.already_sent(sent, key, text):
        return "same"
    # Asked again, as the guest took its time to answer
    if changed_here(sent, key, mark) or gc.host_mark() not in ("", mark):
        gc.remember(sent, key, text)
        return "kept"
    to_host(text)
    gc.remember(sent, key, text)
    # Two leaves may come with no focus's send between them (overlay/ClipSync.qml): this text is no change of the user's
    gc.remember_host(sent, key, gc.host_mark())
    return "taken"


def main(argv):
    args = argv[3:]
    flags = {a for a in args if a in ("--if-changed", "--unshared", "--stop")}
    rest = [a for a in args if a not in flags]
    if len(argv) < 4 or (rest if flags == {"--stop"} else len(rest) != 3 or rest[0] != "--sent" or "--stop" in flags):
        sys.exit(__doc__)
    sock, vm = argv[1], argv[2]
    auto = "--if-changed" in flags
    mon = gc.load_monitor()
    try:
        mark = gc.host_mark() if auto else ""
        mon.deadline = time.monotonic() + mon.DEADLINE
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(mon.TIMEOUT)
        try:
            s.connect(sock)
            agent = gc.Agent(mon, s.makefile("rw"), vm)
            if "--stop" in flags:
                stop(agent)
                return
            known = (lambda text: gc.already_sent(rest[1], rest[2], text)) if auto else (lambda text: False)
            text = take(agent, known, "--unshared" in flags)
        except socket.timeout:
            sys.exit(mon.NO_AGENT)
        except (OSError, ValueError) as e:
            raise gc.Refused(f"{vm} doesn't answer ({getattr(e, 'strerror', None) or e})")
        if auto:
            print(to_host_if_unchanged(text, rest[1], rest[2], mark))
            return
        to_host(text)
        gc.remember(rest[1], rest[2], text)
        print("taken")
    except gc.Refused as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main(sys.argv)
