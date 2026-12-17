"""`nightdrive hub setup USER@HOST|here chat on|off|update` (#5164): Chat's soju on the Hub's machine, as Ask's install.py
puts Ask Claude there.

On: it looks first (nothing changed there): the machine as `hub setup` wants it (remote.py's probe), a Hub running
there (its unit names its data folder, which the notifier reads), its architecture, and Go here to build soju for it.
It says what it will do and asks; after a yes:
  - builds soju for that machine here (build-soju.sh: unmodified, pure Go, with its licence and source's address);
  - copies this checkout's tracked files to ~/.local/share/nightdrive/hub-chat/src there, and soju to …/bin;
  - the password Chat logs in to it with: the one there already, else this computer's own soju's (moved), else new;
  - this computer's own soju, while the Hub's has nothing yet: stopped, and its database copied there whole (networks,
    channels, reserved names' logins, history, read markers); marked moved here (move.py);
  - the user unit nightdrive-hub-chat (service.py: soju and the notifier), enabled and started;
  - with sudo there: `tailscale serve --tls-terminated-tcp=6697` to soju's loopback port (the tailnet's TLS);
  - hub.json in Chat's shared folder here, synced to every computer by the Hub: each one's Chat connects there next.
    It says which commit soju was built from and where this ran from, for `chat update` (hubupdate.py, #5188).
Off: the unit and the serve removed, hub.json taken out (every computer goes back to its own soju). soju's data there
stays (…/hub-chat/soju), said so: the history is the person's.
"""
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "config/hub/lib"))
sys.path.insert(0, str(REPO / "config/hub/ask"))
sys.path.insert(0, str(HERE.parent / "backend"))
import chatd  # noqa: E402
import hubconf  # noqa: E402
import install as ask  # noqa: E402  (Ask's: Local, put, copy's way)
import ircclient  # noqa: E402
import move  # noqa: E402
import remote  # noqa: E402
import settings  # noqa: E402
import soju_service  # noqa: E402

NAME = "nightdrive-hub-chat"
BASE = ".local/share/nightdrive/hub-chat"            # relative to the user's home there
LOOPBACK = 46697                                      # service.py's PORT
ARCHES = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
BUILDS = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/chat"
WAIT = float(os.environ.get("NIGHTDRIVE_HUB_CHAT_WAIT", 90))

# Read only, after remote.PROBE: what Chat's service needs beyond the Hub's own
PROBE = r"""
echo "home=$HOME"
echo "arch=$(uname -m)"
[ -f "$HOME/%(base)s/filled" ] && echo filled=yes || echo filled=no
[ -s "$HOME/%(base)s/password" ] && echo haspw=yes || echo haspw=no
unit="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/nightdrive-hub.service"
[ -f "$unit" ] && echo "data=$(sed -n '/^ExecStart=/s/.* serve --data "\([^"]*\)".*/\1/p' "$unit" | head -n 1)"
python3 -c 'import cryptography' 2>/dev/null && echo crypto=yes || echo crypto=no
""" % {"base": BASE}

ROOT_ON = r"""
set -e
echo "== sudo tailscale serve --bg --tls-terminated-tcp=$TLS_PORT tcp://127.0.0.1:$PORT   (the tailnet's TLS to soju)"
sudo tailscale serve --bg --tls-terminated-tcp="$TLS_PORT" "tcp://127.0.0.1:$PORT"
"""

ROOT_OFF = r"""
echo "== sudo tailscale serve --tls-terminated-tcp=$TLS_PORT off"
sudo tailscale serve --tls-terminated-tcp="$TLS_PORT" off 2>/dev/null
true
"""


def unit(base, data, python):
    """The user unit (the Hub's machine has lingering on, as the Hub needs it): soju and the notifier."""
    return """[Unit]
Description=Nightdrive Hub's Chat: soju, and mentions to the phone
After=network-online.target

[Service]
Environment=CHAT_BIN=%(base)s/bin
ExecStart=%(python)s %(base)s/src/plugins/chat/hub/service.py --base %(base)s --data "%(data)s" --port %(port)d
UMask=0077
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
""" % dict(base=base, data=data, python=python, port=LOOPBACK)


def look(ssh):
    facts = remote.probe(ssh)
    fixes, me = remote.fixes_there(facts)
    _, out, _ = ssh.run("sh -s", input=PROBE)
    facts.update(dict(ln.split("=", 1) for ln in out.splitlines() if "=" in ln))
    facts["me"] = me
    if facts.get("arch") not in ARCHES:
        fixes.append("Its architecture %s: soju is built here for x86_64 or aarch64" % (facts.get("arch") or "?"))
    if not facts.get("data"):
        fixes.append("No Hub runs there (nightdrive-hub.service): nightdrive hub setup %s first" % ssh.target)
    return facts, fixes


def build(arch):
    """soju for arch here (build-soju.sh); its folder, or None."""
    out = BUILDS / ("hub-" + arch)
    r = subprocess.run([str(HERE / "build-soju.sh"), arch, str(out)])
    return out if r.returncode == 0 else None


def can_build():
    return bool(shutil.which("go") and shutil.which("git"))


def copy_code(ssh):
    files = remote.tracked(str(REPO))
    if not files:
        print("Couldn't list Nightdrive's files in %s" % REPO, file=sys.stderr)
        return False
    dest = BASE + "/src"
    unpack = ('umask 077; d="$HOME/%s"; rm -rf "$d.new" && mkdir -p "$d.new" && tar -xf - -C "$d.new" && '
              'rm -rf "$d" && mv "$d.new" "$d"' % dest)
    error = remote.send(ssh, REPO, files, unpack)
    if error is not None:
        print("Couldn't copy Nightdrive's code: %s" % error, file=sys.stderr)
        return False
    return True


def copy_files(ssh, src, files, dest, what):
    unpack = 'umask 077; mkdir -p "$HOME/%s" && tar -xf - -C "$HOME/%s"' % (dest, dest)
    error = remote.send(ssh, src, files, unpack)
    if error is not None:
        print("Couldn't copy %s: %s" % (what, error), file=sys.stderr)
        return False
    return True


def local_soju():
    """This computer's own soju when there is one to move: (Soju, its password), else (None, None)."""
    home = chatd.HOME
    if not move.needed(home):
        return None, None
    s = soju_service.Soju(home)
    try:
        with open(s.account) as f:
            return s, f.read().split("\n")[1]
    except (OSError, IndexError):
        return None, None


def answers(host, password, timeout=None):
    end = time.monotonic() + (WAIT if timeout is None else timeout)
    while True:
        try:
            ircclient.Bouncer(hubconf.addr({"host": host, "port": hubconf.PORT}), soju_service.USER, password).close()
            return True
        except (OSError, ircclient.IRCError):
            if time.monotonic() >= end:
                return False
            time.sleep(3)


def restart_chat():
    """Chat open here: opened again, so it connects to the Hub now."""
    app = REPO / "plugins/chat/app"
    r = subprocess.run(["qs", "list", "-p", str(app)], capture_output=True, text=True) if shutil.which("qs") else None
    if r and "Process ID" in r.stdout:
        subprocess.run([str(REPO / "plugins/chat/bin/chat"), "restart"], capture_output=True)


def start(ssh, password, host):
    code, _, err = ssh.run(remote.sh("systemctl --user daemon-reload && systemctl --user enable %s && "
                                     "systemctl --user restart %s" % (NAME, NAME)))
    if code:
        raise RuntimeError("Couldn't start %s there: %s" % (NAME, remote.clean(err.strip())))
    print("Waiting for Chat's soju at %s:%d…" % (host, hubconf.PORT))
    if not answers(host, password):
        raise RuntimeError("It doesn't answer yet. Its log there: journalctl --user -u %s -n 30" % NAME)


def install(ssh, facts, build_fn, mine, mine_pw, where=None):
    """The steps after the yes; the host Chat connects to, or None when one stopped (said). The move comes last, once
    the Hub's soju answers on the tailnet: a step failing before it leaves this computer's soju as it was, and one
    failing during it leaves it stopped but not marked, so it is started again (and moved again by the next run)."""
    me, home = facts["me"], facts["home"]
    out = build_fn(ARCHES[facts["arch"]])
    if not out or not copy_code(ssh) or not copy_files(ssh, out, ["soju", "sojuctl", "LICENSE", "SOURCE"],
                                                       BASE + "/bin", "soju"):
        return None
    if facts.get("haspw") == "yes" and not mine:
        _, pw, _ = ssh.run(remote.sh('cat "$HOME/%s/password"' % BASE))
        password = pw.strip()
    else:
        password = mine_pw if mine else secrets.token_urlsafe(24)
    ask.put(ssh, BASE + "/password", password + "\n")
    base = "%s/%s" % (home, BASE)
    ask.put(ssh, ".config/systemd/user/%s.service" % NAME, unit(base, facts["data"], facts["python"]))
    print("\nWhat needs root on %s (sudo asks there):" % ssh.target)
    env = "TLS_PORT=%d\nPORT=%d\n" % (hubconf.PORT, LOOPBACK)
    code, _, _ = ssh.run(remote.sh(env + ROOT_ON), tty=True)
    if code:
        print("\nThe sudo step didn't go (above). Fix it, then run this again.")
        return None
    host = os.environ.get("NIGHTDRIVE_HUB_CHAT_HOST") or me["name"]
    start(ssh, password, host)
    if mine:
        print("Stopping Chat's soju here and copying its database…")
        ssh.run(remote.sh("systemctl --user stop %s 2>/dev/null; true" % NAME))
        mine.stop()
        # The Hub's own empty database and its journal go first: a -wal left beside the copy would be read into it
        ssh.run(remote.sh('rm -f "$HOME/%s/soju/soju.db" "$HOME/%s/soju/soju.db-wal" "$HOME/%s/soju/soju.db-shm"'
                          % (BASE, BASE, BASE)))
        files = [f for f in ("soju.db", "soju.db-wal") if os.path.exists(os.path.join(mine.dir, f))]
        if not copy_files(ssh, mine.dir, files, BASE + "/soju", "Chat's database"):
            return None
        start(ssh, password, host)
        move.mark(chatd.HOME, host)
    ssh.run(remote.sh('touch "$HOME/%s/filled"' % BASE))
    import hubupdate    # its stamp: the commit soju was built from, and where this ran from, for update (#5188)
    hubconf.write("hub.json", {"host": host, "port": hubconf.PORT, "user": soju_service.USER, "password": password,
                               **hubupdate.stamp(where or ssh.target)})
    return host


def on(target, ssh=None, build_fn=build, sync=True):
    cfg = settings.load_config()
    if not cfg or not cfg.get("server"):
        print("Join the Hub first (nightdrive hub setup or join): Chat's setting goes to every computer through it.",
              file=sys.stderr)
        return 1
    ssh = ssh or (ask.Local() if target == "here" else remote.Ssh(target))
    try:
        print("Looking at %s (nothing is changed there yet)…" % ssh.target)
        try:
            facts, fixes = look(ssh)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        if build_fn is build and not can_build():
            fixes.append("Here: Go and git build soju for it: sudo dnf install golang git")
        if fixes:
            print("Before Chat can go on %s:" % ssh.target)
            for line in fixes:
                print("  - " + (line if line.startswith(("There:", "Here:")) else "There: " + line))
            return 1
        me, home = facts["me"], facts["home"]
        mine, mine_pw = local_soju()
        # Only into a soju that has never been set up whole (`filled`, written at the end of a run that went): a later
        # run, from any computer, never writes over what the Hub's soju keeps
        moving = mine is not None and facts.get("filled") != "yes"
        print("\nOn %s (%s), this will:" % (ssh.target, me["name"]))
        print("  - build soju %s for it here and copy it, with Nightdrive's code, to ~/%s" % (facts["arch"], BASE))
        if moving:
            print("  - move Chat's soju from this computer there: networks, channels, names, history")
        print("  - start %s (a user service: soju, and mentions to your phone)" % NAME)
        print("  - with sudo there: tailscale serve on port %d, your tailnet's TLS to it" % hubconf.PORT)
        print("  - tell every computer's Chat to connect there (through the Hub)")
        if facts.get("crypto") != "yes":
            print("  Note: no python3-cryptography there, so nothing goes to your phone until it is installed.")
        if not remote.confirm("Go ahead?"):
            print("Nothing changed on %s." % ssh.target)
            return 0
        try:
            host = install(ssh, facts, build_fn, mine if moving else None, mine_pw, target)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        if host is None:
            return 1
        hubconf.share_push()
        if mine is not None and not moving:
            mine.stop()         # moved by Chat over IRC when it opens; not left beside the Hub's meanwhile
        if sync:
            subprocess.run([sys.executable, str(REPO / "config/hub/lib/cli.py"), "sync"], capture_output=True)
            restart_chat()
        print("\nChat's soju runs on the Hub's machine (%s). Every computer's Chat connects there when it opens. "
              "nightdrive hub setup %s chat off removes it." % (host, target))
        return 0
    finally:
        ssh.close()


def off(target, ssh=None, sync=True):
    ssh = ssh or (ask.Local() if target == "here" else remote.Ssh(target))
    try:
        ssh.run(remote.sh("systemctl --user disable --now %s 2>/dev/null; rm -f \"${XDG_CONFIG_HOME:-$HOME/.config}"
                          "/systemd/user/%s.service\"; systemctl --user daemon-reload; true" % (NAME, NAME)))
        print("Removing Chat's TLS port from %s (sudo asks there):" % ssh.target)
        code, _, _ = ssh.run(remote.sh("TLS_PORT=%d\n" % hubconf.PORT + ROOT_OFF), tty=True)
        try:
            os.unlink(os.path.join(hubconf.folder(), "hub.json"))
        except FileNotFoundError:
            pass
        if sync:
            subprocess.run([sys.executable, str(REPO / "config/hub/lib/cli.py"), "sync"], capture_output=True)
            restart_chat()
        print("\nRemoved. soju's data (the history) stays there in ~/%s/soju; every computer's Chat goes back to its "
              "own soju." % BASE)
        return code
    finally:
        ssh.close()


def main(where, state):
    if where != "here" and not remote.is_target(where):
        print("Chat goes on the Hub's machine: nightdrive hub setup USER@HOST chat on (or here)", file=sys.stderr)
        return 2
    if where != "here":
        why = remote.bad_target(where)
        if why:
            print(why, file=sys.stderr)
            return 2
    if state == "update":
        import hubupdate
        return hubupdate.update(where)
    return on(where) if state == "on" else off(where)
