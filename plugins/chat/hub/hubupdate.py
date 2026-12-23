#!/usr/bin/env python3
"""The Hub's soju brought to a moved pin (#5188): `nightdrive hub setup USER@HOST|here chat update`, and what
`nightdrive update` runs.

soju is built from build-poc.sh's pin (soju publishes only source), so a pin raised for a security fix reaches the
network-facing soju, the Hub's, only by building it again. `chat on` writes in hub.json (Chat's shared folder, every
computer's) the tag and commit its soju was built from and where it was set up from ({"soju": COMMIT, "soju_tag":
"v0.11.1", "setup": {"where": "jari@hub" or "here", "from": hubconf.host()}}); update compares that with the pin and,
only when the pin is a newer tag (a computer on stable, with an older pin, never takes it back), builds soju for
the Hub's architecture here, puts it beside the old pair there and renames it over them (a running soju keeps its
binary), restarts the unit and waits for it to answer, then writes the new commit. Only soju: the code there and the
unit stay as `chat on` left them, and nothing needs sudo.

    hubupdate.py pending    exit 1 when the Hub's soju is behind the pin (no network: hub.json only), else 0
    hubupdate.py run        update it without asking (ssh in BatchMode); on failure exit 1 and, as stdout's one
                            line, the command that does it by hand (nightdrive update lists it as a missed step)
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hubsetup  # noqa: E402
from hubsetup import ask, hubconf, remote  # noqa: E402

POC = HERE.parent / "backend/build-poc.sh"
SOJU = ["soju", "sojuctl", "LICENSE", "SOURCE"]


def _poc(pattern):
    try:
        m = re.search(pattern, POC.read_text(), re.M)
    except OSError:
        return None
    return m.group(1) if m else None


def pin():
    """The commit soju is pinned to (build-poc.sh's, which build-soju.sh reads too), or None."""
    return _poc(r"^SOJU_COMMIT=([0-9a-f]{40})")


def pin_tag():
    return _poc(r"^SOJU_TAG=(v[0-9.]+)$")


def version(tag):
    """v0.11.1 as (0, 11, 1), for ordering; None for what isn't a tag."""
    if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]+(\.[0-9]+)*", tag):
        return None
    return tuple(int(n) for n in tag[1:].split("."))


def stamp(where):
    """hub.json's fields that say what the Hub's soju is and where `chat on` reached it from. `from` has the machine
    id's start (hubconf.host()): two default installs are both "fedora"."""
    return {"soju": pin(), "soju_tag": pin_tag(), "setup": {"where": where, "from": hubconf.host()}}


def behind(h):
    """True when the Hub's soju (hub.json h) is older than this checkout's pin. A hub.json from before the stamp counts
    as behind (what its soju was built from isn't known); a newer tag than ours, or the same one, never does: a
    computer on stable, with an older pin, would otherwise take a security fix back, and two pins would keep flipping."""
    if h.get("soju") == pin():
        return False
    mine, theirs = version(pin_tag()), version(h.get("soju_tag"))
    if mine is None:
        return False
    return theirs is None or mine > theirs


def pending():
    """hub.json when the Hub's soju is behind the pin, else None (no Hub's soju, or up to date)."""
    h = hubconf.hub()
    return h if h and behind(h) else None


def by_hand(h, batch=False):
    """The command that updates it by hand, for update's missed steps; None when it can be run from here. batch: by
    itself, so only to an address this computer has from its user or its Hub."""
    setup = h.get("setup") if isinstance(h.get("setup"), dict) else {}
    where = setup.get("where")
    if not isinstance(where, str) or not where:
        return "nightdrive hub setup USER@HOST chat update (the Hub's machine)"
    if where == "here" and setup.get("from") != hubconf.host():
        return "on %s: nightdrive hub setup here chat update" % remote.clean(setup.get("from") or "the Hub's machine")
    if where != "here" and remote.bad_target(where):
        return "nightdrive hub setup USER@HOST chat update (the Hub's machine)"
    if batch and where != "here" and not remote.known(where):     # the synced file's word alone: the user runs it once
        print("    " + remote.unknown(where), file=sys.stderr)
        return "nightdrive hub setup %s chat update" % where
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
    if not commit or not version(pin_tag()):
        print("soju's pin not found in %s" % POC, file=sys.stderr)
        return 1
    if not behind(h):
        print("The Hub's soju is %s already, not older than this computer's pin (%s): nothing to do."
              % (remote.clean(h.get("soju_tag") or h.get("soju") or "?"), pin_tag()), file=sys.stderr)
        return 0
    setup = h.get("setup") if isinstance(h.get("setup"), dict) else {}
    known = setup.get("where")
    if isinstance(known, str) and known and where != known:
        # Another machine with the unit (an old Hub never turned off) would be rebuilt while the real one stays old,
        # and the stamp would then say it was done
        print("Chat's soju was set up on %s, not %s: nightdrive hub setup %s chat update (or chat on again to move it)"
              % (remote.clean(known), where, remote.clean(known)), file=sys.stderr)
        return 1
    if where == "here" and setup.get("from") not in (None, hubconf.host()):
        print("Chat's soju was set up on %s: run this there" % remote.clean(setup["from"]), file=sys.stderr)
        return 1
    ssh = ssh or connect(where, batch)
    try:
        return _update(ssh, where, h, commit, build_fn)
    except remote.SshError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        ssh.close()


def _update(ssh, where, h, commit, build_fn):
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
    # A folder of this run's own ($$): two computers updating at once don't remove each other's half-unpacked files
    unpack = ('umask 077; d="$HOME/%s"; n="$d.new.$$"; mkdir -p "$d" && rm -rf "$n" && mkdir "$n" && '
              'tar -xf - -C "$n" && for f in %s; do mv -f "$n/$f" "$d/$f" || exit 1; done && rmdir "$n"'
              % (dest, " ".join(SOJU)))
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
    whole = hubconf._read("hub.json", {})
    new = stamp(where)
    whole.update(soju=new["soju"], soju_tag=new["soju_tag"])   # setup stays: where `chat on` reached it from
    hubconf.write("hub.json", whole)
    print("The Hub's soju is built from %s now." % commit[:12], file=sys.stderr)
    return 0


def run():
    """nightdrive update's step: 0 when nothing is behind or it went; else 1 and the by-hand command on stdout."""
    h = pending()
    if h is None:
        return 0
    hand = by_hand(h, batch=True)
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
