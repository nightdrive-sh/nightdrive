#!/usr/bin/env python3
"""A running VM's clipboard onto the host's (#3442), the way back of guestclip.py, for garage-ctl clip-from and clip-back
(lib/clip.sh):

    guesttake.py SOCKET VM [--if-changed] --sent FILE KEY

Text only, at most guestclip.py's MAX_BYTES, and not what a password manager in the guest marked as secret. --sent is
guestclip.py's file: what the two clipboards last had in common. So with --if-changed (the window lost the keyboard) the
text the host itself sent prints "same" and stays where it is, and what comes from here isn't sent back at the next focus.

Through the guest agent, the ways guestclip.py has:
  exec   a shell script as root, with wl-paste as the desktop's user
  file   Nightdrive in the guest (config/hypr/scripts/vm-clipboard) writes each text copied there to BACK_FILE, after a
         line with its length. The agent has to make that file, as only root writes in /run, and what it makes anyone in
         the guest can write (and read: so it is emptied once taken). SELinux lets a confined agent read no file of the
         user's own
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
# second, and in an empty one, as the window may be left right after a copy, before the guest has written it
READY_WAIT, COPY_WAIT = 2.5, 0.6
LOOK = 0.1              # between looks at it, also at one caught half written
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


def read_back(agent):
    """BACK_FILE's bytes, None when there is none (the only way opening it to read fails for root)"""
    try:
        h = agent.call("guest-file-open", {"path": gc.BACK_FILE, "mode": "r"})
    except gc.Refused:
        return None
    body = b""
    try:
        while len(body) <= HEADER_MAX + gc.MAX_BYTES:
            r = agent.call("guest-file-read", {"handle": h, "count": HEADER_MAX + gc.MAX_BYTES + 1})
            part = base64.b64decode(r.get("buf-b64", ""))
            body += part
            if r.get("eof") or not part:
                break
    finally:
        agent.call("guest-file-close", {"handle": h})
    return body


def parse_back(body):
    """The text in BACK_FILE: None while its length isn't what its first line says (half written)"""
    head, _, text = body.partition(b"\n")
    words = head.split()
    if len(words) != 2 or words[0] != gc.CLIP_HEADER or not words[1].isdigit() or int(words[1]) != len(text):
        return None
    return text


def by_file(agent):
    body = read_back(agent)
    wait = COPY_WAIT
    if body is None:
        agent.write(gc.BACK_FILE, b"")
        wait = READY_WAIT
    until = time.monotonic() + wait
    while (text := parse_back(body or b"")) is None:
        if time.monotonic() > until:
            raise nothing(agent.vm)
        time.sleep(LOOK)
        body = read_back(agent)
    agent.write(gc.BACK_FILE, b"")
    return text


def take(agent):
    agent.sync()
    ways = gc.routes(agent.vm, gc.enabled_commands(agent.call("guest-info")))
    text = by_exec(agent) if "exec" in ways else None
    if text is None:
        if "file" not in ways:
            raise gc.Refused(gc.exec_failure(agent.vm, {"exitcode": gc.CONFINED}))
        text = by_file(agent)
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


def main(argv):
    rest = argv[3:]
    if_changed = rest[:1] == ["--if-changed"]
    if if_changed:
        rest = rest[1:]
    if len(rest) != 3 or rest[0] != "--sent":
        sys.exit(__doc__)
    sock, vm, sent, key = argv[1], argv[2], rest[1], rest[2]
    mon = gc.load_monitor()
    mon.deadline = time.monotonic() + mon.DEADLINE
    try:
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(mon.TIMEOUT)
        try:
            s.connect(sock)
            text = take(gc.Agent(mon, s.makefile("rw"), vm))
        except socket.timeout:
            sys.exit(mon.NO_AGENT)
        except (OSError, ValueError) as e:
            raise gc.Refused(f"{vm} doesn't answer ({getattr(e, 'strerror', None) or e})")
        if if_changed and gc.already_sent(sent, key, text):
            print("same")
            return
        to_host(text)
        gc.remember(sent, key, text)
        print("taken")
    except gc.Refused as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main(sys.argv)
