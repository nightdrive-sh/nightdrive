#!/usr/bin/env python3
"""The Hub's soju brought to a moved pin (#5188): `nightdrive hub setup USER@HOST|here chat update`, and what
`nightdrive update` runs.

soju is built from build-poc.sh's pin (soju publishes only source), so a pin raised for a security fix reaches the
network-facing soju, the Hub's, only by building it again. `chat on` writes in hub.json (Chat's shared folder, every
computer's) the commit its soju was built from and where it was set up from ({"soju": COMMIT, "setup": {"where":
"jari@hub" or "here", "from": HOST}}); update compares that commit with the pin and, when they differ, builds soju for
the Hub's architecture here, puts it beside the old pair there and renames it over them (a running soju keeps its
binary), restarts the unit and waits for it to answer, then writes the new commit. Only soju: the code there and the
unit stay as `chat on` left them, and nothing needs sudo.

    hubupdate.py pending    exit 1 when the Hub's soju is behind the pin (no network: hub.json only), else 0
    hubupdate.py run        update it without asking (ssh in BatchMode); on failure exit 1 and, as stdout's one
                            line, the command that does it by hand (nightdrive update lists it as a missed step)
"""
import os
import re
import socket
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hubsetup  # noqa: E402
from hubsetup import ask, hubconf, remote  # noqa: E402

POC = HERE.parent / "backend/build-poc.sh"
SOJU = ["soju", "sojuctl", "LICENSE", "SOURCE"]


def pin():
    """The commit soju is pinned to (build-poc.sh's, which build-soju.sh reads too), or None."""
    try:
        m = re.search(r"^SOJU_COMMIT=([0-9a-f]{40})", POC.read_text(), re.M)
    except OSError:
        return None
    return m.group(1) if m else None


def stamp(where):
    """hub.json's fields that say what the Hub's soju is and where `chat on` reached it from."""
    return {"soju": pin(), "setup": {"where": where, "from": socket.gethostname().split(".")[0]}}


def pending():
    """hub.json when the Hub's soju is behind the pin, else None (no Hub's soju, or up to date). A hub.json from
    before the stamp counts as behind: what its soju was built from isn't known."""
    h = hubconf.hub()
    if not h or h.get("soju") == pin():
        return None
    return h


def by_hand(h):
    """The command that updates it by hand, for update's missed steps; None when it can be run from here."""
    setup = h.get("setup") if isinstance(h.get("setup"), dict) else {}
    where = setup.get("where")
    if not isinstance(where, str) or not where:
        return "nightdrive hub setup USER@HOST chat update (the Hub's machine)"
    if where == "here" and setup.get("from") != socket.gethostname().split(".")[0]:
        return "on %s: nightdrive hub setup here chat update" % remote.clean(setup.get("from") or "the Hub's machine")
    if where != "here" and remote.bad_target(where):
        return "nightdrive hub setup USER@HOST chat update (the Hub's machine)"
    if not hubsetup.can_build():
        return "sudo dnf install golang git, then nightdrive hub setup %s chat update" % where
    return None


def connect(where, batch):
    if where == "here":
        return ask.Local()
    ssh = remote.Ssh(where)
    if batch:
        # From nightdrive update: a password or host key to answer fails at once (a missed step) instead of waiting
        ssh.opts += ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
    return ssh


def update(where, ssh=None, build_fn=hubsetup.build, batch=False):
    """The Hub's soju rebuilt and restarted there; 0 when it went (or was up to date), 1 after saying why."""
    h = hubconf.hub()
    if not h:
        print("Chat's soju isn't on the Hub (no hub.json here): nightdrive hub setup %s chat on" % where,
              file=sys.stderr)
        return 1
    commit = pin()
    if not commit:
        print("soju's pin not found in %s" % POC, file=sys.stderr)
        return 1
    ssh = ssh or connect(where, batch)
    try:
        code, out, err = ssh.run(remote.sh('uname -m; test -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/%s'
                                           '.service" && echo unit' % hubsetup.NAME))
        if code and not out:
            print("Couldn't reach %s: %s" % (ssh.target, remote.clean(err.strip()) or "exit %d" % code),
                  file=sys.stderr)
            return 1
        lines = out.split()
        arch = hubsetup.ARCHES.get(lines[0] if lines else "")
        if "unit" not in lines:
            print("Chat isn't set up on %s (no %s unit): nightdrive hub setup %s chat on"
                  % (ssh.target, hubsetup.NAME, where), file=sys.stderr)
            return 1
        if not arch:
            print("%s's architecture isn't one soju is built for here" % ssh.target, file=sys.stderr)
            return 1
        print("Building soju for %s (%s)…" % (ssh.target, arch), file=sys.stderr)
        built = build_fn(arch)
        if not built:
            return 1
        # Beside the old pair, then renamed over them: a running soju keeps its binary until the restart
        dest = hubsetup.BASE + "/bin"
        unpack = ('umask 077; d="$HOME/%s"; rm -rf "$d.new" && mkdir -p "$d.new" "$d" && tar -xf - -C "$d.new" && '
                  'for f in %s; do mv -f "$d.new/$f" "$d/$f" || exit 1; done && rmdir "$d.new"' % (dest, " ".join(SOJU)))
        error = remote.send(ssh, built, SOJU, unpack)
        if error is not None:
            print("Couldn't copy soju to %s: %s" % (ssh.target, error), file=sys.stderr)
            return 1
        code, _, err = ssh.run(remote.sh("systemctl --user restart %s" % hubsetup.NAME))
        if code:
            print("Couldn't restart %s there: %s" % (hubsetup.NAME, remote.clean(err.strip())), file=sys.stderr)
            return 1
        if not hubsetup.answers(h["host"], h["password"]):
            print("The Hub's soju doesn't answer after its restart. Its log there: journalctl --user -u %s -n 30"
                  % hubsetup.NAME, file=sys.stderr)
            return 1
    finally:
        ssh.close()
    whole = hubconf._read("hub.json", {})
    whole.update(stamp(where))
    hubconf.write("hub.json", whole)
    print("The Hub's soju is built from %s now." % commit[:12], file=sys.stderr)
    return 0


def run():
    """nightdrive update's step: 0 when nothing is behind or it went; else 1 and the by-hand command on stdout."""
    h = pending()
    if h is None:
        return 0
    hand = by_hand(h)
    if hand is None:
        setup = h["setup"]
        if update(setup["where"], batch=True) == 0:
            return 0
        hand = "nightdrive hub setup %s chat update" % setup["where"]
    print(hand)
    return 1


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) == 2 else ""
    if what == "pending":
        sys.exit(1 if pending() else 0)
    if what == "run":
        sys.exit(run())
    print("hubupdate.py pending|run", file=sys.stderr)
    sys.exit(2)
