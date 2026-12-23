"""`nightdrive hub setup USER@HOST`: the Hub on another Linux machine, over ssh (#4332).

    nightdrive hub setup USER@HOST [--port N] [--owner LOGIN]     (or ssh://USER@HOST[:PORT], or a Host from ~/.ssh/config
                                                                   as ssh:NAME)

First it only looks (one ssh session, nothing written there): Linux, systemd's user services, Python 3.9+ with sqlite3,
tar, not root, and Tailscale installed, logged in, with MagicDNS and HTTPS certificates; and Tailscale on this computer,
which has to reach the Hub. Every fix is named in a line and it stops. A Hub answering there already is only joined.
Otherwise it fetches the Hub's code here (setup.fetch(): GitHub's pinned commit, or HUB_FROM), says which code and
what it will do there, and asks; only after a yes does it copy the code's tracked files to ~/.local/share/nightdrive/
hub-src there, run its install-server.sh with ssh -t, and then the two steps
that need root there (linger, tailscale serve of the Hub's socket) with sudo over ssh -t, so the password is asked on
that machine's sudo. Then it joins this computer to https://NAME:PORT.

One ssh connection is shared by every step (ControlMaster), so a password or key is asked once. It is opened by itself
before the first command (Ssh.connect), with the terminal and nothing captured, so its questions can be answered (#5760).
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings  # noqa: E402
import setup  # noqa: E402

# A Hub just put on the tailnet may take most of a minute to answer: the machine's MagicDNS name reaching this
# computer, and tailscale serve's first certificate (a real run waited past setup's 15 s, #4332)
SERVE_WAIT = float(os.environ.get("NIGHTDRIVE_HUB_SETUP_WAIT", 90))
# Seconds for the login: a person types a password or approves the key in 1Password meanwhile
CONNECT_WAIT = float(os.environ.get("NIGHTDRIVE_HUB_SSH_WAIT", 120))
RUN_WAIT = 120                               # for one captured command there
SEND_WAIT = 300                              # for the code's copy
DEST = ".local/share/nightdrive/hub-src"     # the code there, relative to its home (ssh starts in it)

# Sent to `sh -s` there: key=value lines, then tailscale status --json after a line "---". Reads only.
PROBE = r"""
echo "os=$(uname -s)"
echo "uid=$(id -u)"
echo "user=$(id -un)"
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    echo systemd=yes; else echo systemd=no; fi
py=""
for c in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9; do
    p="$(command -v "$c" 2>/dev/null)" || continue
    if "$p" -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then py="$p"; break; fi
done
echo "python=$py"
command -v tar >/dev/null 2>&1 && echo tar=yes || echo tar=no
if command -v tailscale >/dev/null 2>&1; then
    echo tailscale=yes; echo ---; tailscale status --json 2>/dev/null
else
    echo tailscale=no
fi
"""

# The root steps, run with ssh -t so sudo asks there; SERVE and PORT are put in front
ROOT_STEPS = r"""
sock="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/nightdrive-hub/hub.sock"
me="$(id -un)"
if [ "$(loginctl show-user "$me" -p Linger --value 2>/dev/null)" != yes ]; then
    echo "== sudo loginctl enable-linger $me   (the Hub keeps running when you are logged out)"
    sudo loginctl enable-linger "$me" || exit 1
fi
if [ "$SERVE" = 1 ]; then
    echo "== sudo tailscale serve --bg --https=$PORT unix:$sock   (the tailnet's HTTPS to the Hub)"
    sudo tailscale serve --bg --https="$PORT" "unix:$sock" || exit 1
fi
"""


def is_target(where):
    """True for what goes over ssh: USER@HOST, ssh://…, ssh:NAME (a URL or here is something else). Whether ssh may
    be given it is bad_target's."""
    return where.startswith(("ssh://", "ssh:")) or ("@" in where and "://" not in where)


# Whatever is handed to ssh as its destination (after ssh:'s prefix): no spaces or control characters, and no part
# that ssh could read as an option (#4349: "-oProxyCommand=…" from the launcher or Claude's tools)
TARGET = re.compile(r"^(ssh://)?([A-Za-z0-9_.][A-Za-z0-9_.+-]*@)?[A-Za-z0-9_\[][A-Za-z0-9._:\[\]%-]*$")


def unknown(where):
    """Why `nightdrive update` didn't go to where by itself (known): in the user's words, by the command to run"""
    return ("%s: an address from a synced file, where this computer hasn't gone before. Run the command only if that is your "
            "Hub's machine" % clean(ssh_target(where)))


def ssh_target(where):
    """The destination ssh gets for where: ssh:NAME's NAME, else where itself."""
    return where[4:] if where.startswith("ssh:") and not where.startswith("ssh://") else where


def bad_target(where):
    """Why where can't go to ssh, or None."""
    if not TARGET.match(ssh_target(where)):
        return "%r isn't an ssh login: USER@HOST, ssh://USER@HOST[:PORT] or ssh:NAME (a Host in ~/.ssh/config)" % (
            clean(where),)
    return None


# Where a service on the Hub was set up is kept in a synced file, for every computer to update it from; so that file, which
# the Hub or any device could change, would say where `nightdrive update` opens ssh unasked, with this user's keys. It goes
# only where the user has set something up from this computer, or to the Hub this computer joined.
def known_file():
    return settings.state_dir() / "ssh-targets.json"


def remember(where):
    """The user gave this address themselves (hub setup)."""
    got = settings.read_json(known_file(), [])
    got = got if isinstance(got, list) else []
    if where not in got:
        settings.write_json(known_file(), [*got, where])


def known(where):
    got = settings.read_json(known_file(), [])
    if isinstance(got, list) and where in got:
        return True
    host = ssh_target(where).removeprefix("ssh://").rpartition("@")[2]
    host = re.sub(r":[0-9]+$", "", host).lower()
    hub = (urllib.parse.urlsplit((settings.load_config() or {}).get("url") or "").hostname or "").lower()
    # Its short name too, but never another domain's machine of that name
    return bool(host) and host in (hub, hub.split(".")[0])


def clean(text):
    """text without control characters (the other machine's words, printed here)."""
    return "".join(c for c in str(text) if c.isprintable())


class SshError(RuntimeError):
    """The other machine can't be reached or doesn't answer: one line for the person."""


class Ssh:
    """ssh to one target, one connection shared by every call. run and cmd raise SshError when it doesn't open."""

    def __init__(self, target):
        self.target = ssh_target(target)
        # A short path: a socket's name may be at most ~100 bytes
        self.dir = tempfile.mkdtemp(prefix="ndhub-ssh-", dir="/tmp")
        self.opts = ["-o", "ControlMaster=auto", "-o", "ControlPath=%s/c" % self.dir, "-o", "ControlPersist=600"]
        self.connected = False

    def connect(self):
        """Opens the shared connection, again if it has ended (a question left for over ControlPersist's time). A command's own input and captured output would hide what ssh says while
        it asks for a password, and a time limit there would run out in the middle of it (#5760)."""
        if self.connected and self.control("check"):
            return
        self.connected = False
        sys.stdout.flush()
        # On stderr: `nightdrive update` reads the stdout of rules_setup.py's and hubupdate.py's run
        print("Connecting to %s… (approve the key in 1Password if it asks)" % self.target, file=sys.stderr, flush=True)
        try:
            # ssh asks on the terminal itself (/dev/tty), so stdin stays for this command's own questions
            p = subprocess.Popen(["ssh"] + self.opts + ["--", self.target, "true"], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL)
        except FileNotFoundError:
            raise SshError("ssh isn't installed on this computer: sudo dnf install openssh-clients") from None
        try:
            code = p.wait(CONNECT_WAIT)
        except subprocess.TimeoutExpired:
            stop(p)
            raise SshError("\nNo ssh login to %s in %d s. Approve the key in 1Password when it asks, or put a key there "
                           "with ssh-copy-id; check that ssh %s works in your terminal, then run this again." %
                           (self.target, CONNECT_WAIT, self.target)) from None
        except KeyboardInterrupt:
            stop(p)
            raise SshError("\nStopped before the login to %s." % self.target) from None
        if code == 255 or code < 0:         # ssh's own failure; any other code is the login shell's, so it got in
            raise SshError("Couldn't log in to %s over ssh (its reason is above). Approve the key in 1Password when it "
                           "asks, or put a key there with ssh-copy-id; check that ssh %s works in your terminal, then "
                           "run this again." % (self.target, self.target))
        self.connected = True

    def cmd(self, command, tty=False):
        self.connect()
        # "--": the target is never read as an option, whatever bad_target missed
        return ["ssh"] + self.opts + (["-t"] if tty else []) + ["--", self.target, command]

    def run(self, command, input=None, tty=False):
        """Captured: (code, out, err). tty: shown as it comes, sudo asking there (its code only)."""
        if tty:
            sys.stdout.flush()
            return subprocess.run(self.cmd(command, tty=True)).returncode, "", ""
        return captured(self.cmd(command), input, self.target)

    def close(self):
        if self.connected:
            self.control("exit")            # or ControlPersist ends it
        shutil.rmtree(self.dir, ignore_errors=True)

    def control(self, what):
        """Asks the shared connection to `check` (is it there) or `exit`: whether it did."""
        try:
            return subprocess.run(["ssh"] + self.opts + ["-O", what, "--", self.target], capture_output=True,
                                  timeout=15).returncode == 0
        except subprocess.TimeoutExpired:
            return False


def stop(p):
    """Ends ssh with SIGTERM first: at a password it turns the terminal's echo back on, which SIGKILL would leave off."""
    p.terminate()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()


def captured(cmd, input, target, cwd=None):
    """cmd's (code, out, err); SshError when it takes over RUN_WAIT."""
    try:
        r = subprocess.run(cmd, input=input, capture_output=True, text=True, timeout=RUN_WAIT, cwd=cwd)
    except subprocess.TimeoutExpired:
        raise SshError("%s didn't answer in %d s: run this again once it does" % (target, RUN_WAIT)) from None
    return r.returncode, r.stdout, r.stderr


def probe(ssh):
    """{key: value, "status": tailscale's JSON text or None}, or raises RuntimeError when ssh can't get there."""
    code, out, err = ssh.run("sh -s", input=PROBE)
    if code == 255 or "os=" not in out:
        raise RuntimeError("Couldn't reach %s over ssh: %s\nCheck that ssh %s works in your terminal (a key, or "
                           "the password), then run this again." % (ssh.target, clean((err or out).strip()) or
                                                                    "exit %d" % code, ssh.target))
    head, _, status = out.partition("\n---\n")
    # Printed here, so without the other machine's control characters
    facts = dict((k, clean(v)) for k, v in (ln.split("=", 1) for ln in head.splitlines() if "=" in ln))
    facts["status"] = status if facts.get("tailscale") == "yes" else None
    return facts


def fixes_there(facts):
    """(fixes, me) for the other machine: what it lacks, and its Tailscale name once that is up."""
    out = []
    if facts.get("os") != "Linux":
        return ["It isn't Linux (%s): the Hub runs on Linux with systemd" % (facts.get("os") or "?")], None
    if facts.get("uid") == "0":
        out.append("You logged in as root: log in as the user whose Hub it is (USER@HOST), who may use sudo")
    if facts.get("systemd") != "yes":
        out.append("No systemd user services (systemctl --user): the Hub runs as one")
    if not facts.get("python"):
        out.append("No Python 3.9 or newer with sqlite3: sudo dnf install python3 (apt install python3)")
    if facts.get("tar") != "yes":
        out.append("No tar, which copies the Hub's code: sudo dnf install tar (apt install tar)")
    if facts.get("tailscale") != "yes":
        out.append("Tailscale isn't installed: tailscale.com/download, then sudo systemctl enable --now "
                   "tailscaled and sudo tailscale up")
        return out, None
    ts, me = setup.read_status(facts["status"])
    out += [ln.replace(" here:", ":") for ln in ts]          # the line already says "There:"
    return out, me


def local_login():
    """This computer's Tailscale login (the owner of a Hub on a tagged machine), or None."""
    import json
    try:
        st = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True,
                                       timeout=15).stdout)
        return st["User"][str(st["Self"]["UserID"])]["LoginName"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def tracked(src):
    """The files git tracks in src that are there (a deletion not committed left out), for tar's --null -T -; None
    when src isn't a git checkout."""
    r = setup.git(src, "ls-files", "-z")
    if r.returncode:
        return None
    return [f for f in r.stdout.split("\0") if f and os.path.lexists(os.path.join(src, f))]


def send(ssh, src, files, unpack):
    """src's files as a tar to unpack's stdin there (an sh script). None when it went, else what it said."""
    cmd = ssh.cmd(sh(unpack))
    with tempfile.TemporaryFile() as names:
        # The names from a file, not a pipe: tar stops reading them while nothing takes its output, so a list longer
        # than a pipe holds (64 KB on x86_64, 256 KB with 16 KB pages) hung here before ssh was started (#4555)
        names.write(b"".join(os.fsencode(f) + b"\0" for f in files))
        names.seek(0)
        tar = subprocess.Popen(["tar", "-C", str(src), "-cf", "-", "--no-recursion", "--null", "-T", "-"],
                               stdin=names, stdout=subprocess.PIPE)
    try:
        r = subprocess.run(cmd, stdin=tar.stdout, capture_output=True, text=True, timeout=SEND_WAIT)
    except subprocess.TimeoutExpired:
        return "it didn't finish in %d s" % SEND_WAIT
    finally:
        tar.stdout.close()
        code = tar.wait()
    return clean((r.stderr or r.stdout).strip()) if code or r.returncode else None


def copy(ssh, src):
    """The checkout's tracked files (`git ls-files`: no .git, nothing left over or hidden that isn't the Hub's) to
    DEST there, swapped in whole. True when it went."""
    files = tracked(src)
    if not files:
        print("Couldn't list the Hub's files in %s: it should be a git checkout of nightdrive-hub" % src,
              file=sys.stderr)
        return False
    unpack = ('d=%s; rm -rf "$d.new" && mkdir -p "$d.new" && tar -xf - -C "$d.new" && rm -rf "$d" && '
              'mv "$d.new" "$d"' % DEST)
    error = send(ssh, src, files, unpack)
    if error is not None:
        print("Couldn't copy the Hub's code to %s: %s" % (ssh.target, error), file=sys.stderr)
        return False
    print("The Hub's code: copied to ~/%s there" % DEST)
    return True


def wait(url):
    """True once the Hub answers at url, asked again for up to SERVE_WAIT seconds."""
    end = time.monotonic() + SERVE_WAIT
    told = False
    while True:
        if setup.answers(url):
            return True
        if time.monotonic() >= end:
            return False
        if not told:
            print("Waiting for %s to answer (its name and HTTPS certificate on the tailnet)…" % url)
            sys.stdout.flush()
            told = True
        time.sleep(3)


def sh(script):
    """A script for the other machine's sh, whatever its login shell is (fish takes no sh syntax)."""
    return "sh -c " + shlex.quote(script)


def confirm(question):
    try:
        return input(question + " [Y/n] ").strip().lower() in ("", "y", "yes")
    except EOFError:
        return False


def setup_there(target, port=None, owner=None):
    why = bad_target(target)
    if why:
        print(why, file=sys.stderr)
        return 2
    port = port or setup.PORT
    here_fixes, _ = setup.tailscale()
    ssh = Ssh(target)
    try:
        print("Looking at %s over ssh (nothing is changed there yet)…" % ssh.target)
        try:
            facts = probe(ssh)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        fixes, me = fixes_there(facts)
        if fixes or here_fixes:
            print("Before the Hub can go on %s:" % ssh.target)
            for line in fixes:
                print("  - There: " + line)
            for line in here_fixes:
                print("  - On this computer: " + line)
            if fixes:
                print("The There steps run on that machine: ssh -t %s, then the command." % ssh.target)
            print("Then run nightdrive hub setup %s again." % target)
            return 1
        url = os.environ.get("NIGHTDRIVE_HUB_SETUP_URL") or "https://%s:%d" % (me["name"], port)
        if setup.answers(url):
            print("The Hub runs on %s already, at %s." % (ssh.target, url))
            print(setup.update_hint())
            return setup.join(url)
        if me["tagged"] and not owner:
            owner = local_login()
            if not owner:
                print("%s is tagged in Tailscale, so it has no user to let in: say whose Hub it is with "
                      "nightdrive hub setup %s --owner you@example.com" % (ssh.target, target))
                return 1
        # Fetched before the question, so it can say which code runs there (nothing there is changed yet)
        try:
            src, what = setup.fetch()
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        print("\nOn %s (%s, %s), this will:" % (ssh.target, me["name"], facts["python"]))
        print("  - copy the Hub's code to ~/%s: %s" % (DEST, what))
        print("  - run its install-server.sh --port %d%s: the Hub as %s's own systemd service, its data in "
              "~/nightdrive-hub, a copy each night" % (port, " --owner " + owner if owner else "", facts["user"]))
        print("  - with sudo there, where it asks for the password: loginctl enable-linger (it keeps running when "
              "you are logged out) and tailscale serve on port %d (HTTPS from your tailnet only)" % port)
        print("  - join this computer to %s" % url)
        if not confirm("Go ahead?"):
            print("Nothing changed on %s." % ssh.target)
            return 0
        if not copy(ssh, src):
            return 1
        cmd = "cd %s && bash install-server.sh --port %d" % (DEST, port)
        if owner:
            cmd += " --owner " + shlex.quote(owner)
        print("Running on %s: %s\n" % (ssh.target, cmd))
        code, _, _ = ssh.run(sh(cmd), tty=True)
        if code:
            print("\nThe Hub's install on %s stopped (above). Fix what it says, then run nightdrive hub setup %s "
                  "again." % (ssh.target, target))
            return code
        serve = 0 if setup.answers(url) else 1
        print("\nWhat needs root on %s, the sudo lines above (sudo asks there):" % ssh.target)
        code, _, _ = ssh.run(sh("SERVE=%d PORT=%d\n%s" % (serve, port, ROOT_STEPS)), tty=True)
        if code:
            print("\nA sudo step on %s didn't go (above). Run it there yourself, then nightdrive hub setup %s again."
                  % (ssh.target, target))
            return code
        if not wait(url):
            print("\nThe Hub doesn't answer at %s yet. Its log there: ssh %s journalctl --user -u nightdrive-hub "
                  "-n 20" % (url, ssh.target))
            return 1
        print()
        return setup.join(url, installed=True)
    finally:
        ssh.close()
