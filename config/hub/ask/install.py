"""`nightdrive hub setup USER@HOST|here ask on|off`: Ask Claude on the Hub's machine (#4399, #4421).

On: it looks first (nothing changed there): the Hub's machine as `hub setup` wants it (remote.py's probe), systemd 250
or newer (encrypted credentials), Claude Code installed there for its user (~/.local/share/claude/versions), this computer joined
to a Hub and Claude Code here. It says what it will do and asks; after a yes:
  - copies this checkout's tracked files to ~/.local/share/nightdrive/hub-ask/src there (the Hub's MCP server and
    the Hub client run from them; home/ beside it is the service's HOME, the copy of Tasks, Notes, Inbox and
    Podcasts);
  - runs `claude setup-token` here (a browser sign-in) and asks for the token it printed. It goes over ssh into a file
    of RAM there ($XDG_RUNTIME_DIR, 600), which the sudo step encrypts with the machine's own key
    (`systemd-creds encrypt` into /etc/credstore.encrypted/) and removes. Only systemd decrypts it, for the service
    alone ($CREDENTIALS_DIRECTORY). Done again only with --new-token, or when none was set;
  - with sudo there (ssh -t, the password asked there): the unit /etc/systemd/system/nightdrive-hub-ask.service
    (unit()), enabled and started, and `tailscale serve --https=8471` to its socket.
A system unit run as the user rather than a user unit: a user unit can load an encrypted credential only from
systemd 256 on, and EL9 has 252. Its sandbox shows it only its own folder of the home and Claude Code, read-only: the
folder of its versions, never the link to one in ~/.local/bin, as SELinux stops systemd from binding a file into the
empty home (claudebin.py, #6180). When it doesn't come up, started.py says why.

Off: the unit stopped and removed, the token's file and the serve gone, and the folder with the copy. The token
itself stays valid at Anthropic until it is revoked at https://claude.ai/settings/claude-code.
"""
import getpass
import os
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(HERE), str(REPO / "config/hub/lib")]
import remote  # noqa: E402
import settings  # noqa: E402
import started  # noqa: E402

PORT = 8471
NAME = "nightdrive-hub-ask"
BASE = ".local/share/nightdrive/hub-ask"            # relative to the user's home there
CRED = "/etc/credstore.encrypted/nightdrive-hub-ask.claude-token"
SOCK = "/run/nightdrive-hub-ask/ask.sock"
TOKEN = re.compile(r"^sk-ant-oat01-[A-Za-z0-9_-]{20,}$")
WAIT = float(os.environ.get("NIGHTDRIVE_HUB_ASK_WAIT", 90))

# Read only, after remote.PROBE: what the service needs beyond the Hub's own
PROBE = r"""
echo "home=$HOME"
echo "systemd=$(systemctl --version 2>/dev/null | sed -n '1s/^systemd \([0-9]*\).*/\1/p')"
command -v systemd-creds >/dev/null 2>&1 && echo creds=yes || echo creds=no
c=no; for f in "$HOME"/.local/share/claude/versions/[0-9]*; do [ -f "$f" ] && [ -s "$f" ] && [ -x "$f" ] && c=yes; done; echo claude=$c
[ -f "$HOME/%s/token-set" ] && echo token=yes || echo token=no
""" % BASE

# The root steps for on, with ssh -t; TOKEN (a file or ""), UNIT and PORT are put in front
ROOT_ON = r"""
set -e
trap '[ -z "$TOKEN" ] || rm -f "$TOKEN"' EXIT
if [ -n "$TOKEN" ]; then
    echo "== sudo systemd-creds encrypt   (the token, with this machine's key, into /etc/credstore.encrypted)"
    sudo mkdir -p -m 700 /etc/credstore.encrypted
    sudo systemd-creds encrypt --name=claude-token "$TOKEN" "$CRED"
    rm -f "$TOKEN"
    touch "$BASE/token-set"
fi
echo "== sudo install $UNIT_NAME.service; systemctl enable, restart"
sudo install -m 644 -o root -g root "$UNIT" "/etc/systemd/system/$UNIT_NAME.service"
sudo systemctl daemon-reload
sudo systemctl enable "$UNIT_NAME.service"
sudo systemctl restart "$UNIT_NAME.service"
echo "== sudo tailscale serve --bg --https=$PORT unix:$SOCK   (the tailnet's HTTPS to it)"
sudo tailscale serve --bg --https="$PORT" "unix:$SOCK"
"""

ROOT_OFF = r"""
echo "== sudo systemctl disable --now $UNIT_NAME; the unit, the token's file and tailscale serve on $PORT removed"
sudo systemctl disable --now "$UNIT_NAME.service" 2>/dev/null
sudo rm -f "/etc/systemd/system/$UNIT_NAME.service" "$CRED"
sudo systemctl daemon-reload
sudo tailscale serve --https="$PORT" off 2>/dev/null
rm -rf "$BASE"
true
"""


def unit(user, home, python, hub, hub_id, owner, limit):
    """The system unit, run as the user, sandboxed to its own folder (UMask 077: what it writes is the user's alone).
    hub_id: the Hub's id as this computer syncs with it; the service's copy joins that Hub again when its own differs
    (joined.py), and only this, run by the person, changes it (#4679)."""
    base = "%s/%s" % (home, BASE)
    cmd = " ".join(shlex.quote(w) for w in (
        python, base + "/src/config/hub/ask/server.py", "--socket", SOCK, "--hub", hub, "--hub-id", hub_id,
        "--owner", owner, "--claude", home + "/.local/share/claude/versions", "--limit", str(limit)))
    return """[Unit]
Description=Nightdrive Hub's Ask Claude: Tasks, Notes, Inbox and Podcasts while your computer is off
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User=%(user)s
Environment=HOME=%(base)s/home
WorkingDirectory=%(base)s/home
ExecStart=%(cmd)s
LoadCredentialEncrypted=claude-token:%(cred)s
RuntimeDirectory=nightdrive-hub-ask
RuntimeDirectoryMode=0700
UMask=0077
Restart=on-failure
RestartSec=10
ProtectSystem=strict
ProtectHome=tmpfs
BindPaths=%(base)s
BindReadOnlyPaths=%(home)s/.local/share/claude
PrivateTmp=yes
PrivateDevices=yes
NoNewPrivileges=yes
CapabilityBoundingSet=
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
MemoryMax=2G
TasksMax=256

[Install]
WantedBy=multi-user.target
""" % dict(user=user, base=base, home=home, cmd=cmd, cred=CRED)


class Local:
    """remote.Ssh's calls on this computer, for `here`."""
    target = "this computer"

    def run(self, command, input=None, tty=False):
        if tty:
            sys.stdout.flush()
            return subprocess.run(["sh", "-c", command], cwd=str(Path.home())).returncode, "", ""
        return remote.captured(["sh", "-c", command], input, self.target, cwd=str(Path.home()))

    def cmd(self, command, tty=False):
        return ["sh", "-c", command]

    def close(self):
        pass


def look(ssh):
    """(facts, fixes): remote.probe's and this service's own."""
    facts = remote.probe(ssh)
    fixes, me = remote.fixes_there(facts)
    code, out, _ = ssh.run("sh -s", input=PROBE)
    facts.update(dict(ln.split("=", 1) for ln in out.splitlines() if "=" in ln))
    facts["me"] = me
    try:
        version = int(facts.get("systemd") or 0)
    except ValueError:
        version = 0
    if version and version < 250:
        fixes.append("systemd %d: the token's encrypted credential needs systemd 250 or newer" % version)
    if facts.get("creds") != "yes":
        fixes.append("No systemd-creds, which encrypts the token there")
    if facts.get("claude") != "yes":
        fixes.append("Claude Code isn't installed for %s: curl -fsSL https://claude.ai/install.sh | bash" %
                     (facts.get("user") or "that user"))
    return facts, fixes


def copy(ssh):
    """This checkout's tracked files to BASE/src there, swapped in whole."""
    files = remote.tracked(str(REPO))
    if not files:
        print("Couldn't list Nightdrive's files in %s" % REPO, file=sys.stderr)
        return False
    dest = BASE + "/src"
    unpack = ('umask 077; d="$HOME/%s"; mkdir -p "$HOME/%s/home" && rm -rf "$d.new" && mkdir -p "$d.new" && '
              'tar -xf - -C "$d.new" && rm -rf "$d" && mv "$d.new" "$d"' % (dest, BASE))
    error = remote.send(ssh, REPO, files, unpack)
    if error is not None:
        print("Couldn't copy Nightdrive's code: %s" % error, file=sys.stderr)
        return False
    print("Nightdrive's code (%d files): copied to ~/%s there" % (len(files), dest))
    return True


def new_token():
    """`claude setup-token` here, then the token it printed, pasted (not echoed). None when none came."""
    claude = shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    print("\nClaude Code signs you in in the browser and prints a long-lived token for the Hub (it uses your "
          "subscription, as Claude Code does).")
    subprocess.run([claude, "setup-token"])
    for _ in range(3):
        try:
            tok = getpass.getpass("Paste the token it printed (sk-ant-oat01-…, not shown): ").strip()
        except EOFError:
            return None
        if TOKEN.match(tok):
            return tok
        print("That isn't the token: it starts sk-ant-oat01-")
    return None


def put(ssh, path, text):
    """Writes text to path there (relative to its home or $XDG_RUNTIME_DIR's), the user's alone."""
    code, _, err = ssh.run(remote.sh('umask 077; mkdir -p "$(dirname "%s")" && cat > "%s"' % (path, path)),
                           input=text)
    if code:
        raise RuntimeError("Couldn't write %s there: %s" % (path, remote.clean(err.strip())))


def answers(url):
    try:
        with urllib.request.urlopen(url + "/api/ask/state", timeout=10, context=ssl.create_default_context()) as r:
            return r.status == 200
    except (OSError, ValueError):
        return False


def wait(url, ssh):
    """None once it answers, else why it doesn't, in lines: at the end of WAIT, or as soon as it won't by waiting."""
    end, before = time.monotonic() + WAIT, None
    while True:
        if answers(url):
            return None
        facts, log = started.look(ssh, NAME)
        if before is None:
            before = started.restarts(facts)
        if started.given_up(facts, before) or time.monotonic() >= end:
            return started.why(facts, log, NAME, url)
        time.sleep(3)


def on(target, limit=30, again=False, ssh=None):
    cfg = settings.load_config()
    if not cfg:
        print("Join the Hub first (nightdrive hub setup or join): the service syncs with the Hub this computer "
              "uses.", file=sys.stderr)
        return 1
    st = settings.read_json(settings.status_file(), {}) or {}
    if not cfg.get("server") or st.get("state") == "hub_changed":
        # The service takes the Hub this computer syncs with, by its id: one this computer hasn't confirmed isn't it
        print("This computer doesn't sync with the Hub at %s yet%s: nightdrive hub join %s first, then this again." %
              (cfg["url"], " (another Hub answers there)" if cfg.get("server") else "", cfg["url"]), file=sys.stderr)
        return 1
    owner = remote.local_login()
    if not owner:
        print("Tailscale doesn't say who you are here (tailscale status): the service lets in only your login.",
              file=sys.stderr)
        return 1
    ssh = ssh or (Local() if target == "here" else remote.Ssh(target))
    try:
        print("Looking at %s (nothing is changed there yet)…" % ssh.target)
        try:
            facts, fixes = look(ssh)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        if fixes:
            print("Before Ask Claude can go on %s:" % ssh.target)
            for line in fixes:
                print("  - There: " + line)
            return 1
        me, home, user = facts["me"], facts["home"], facts["user"]
        url = os.environ.get("NIGHTDRIVE_HUB_ASK_URL") or "https://%s:%d" % (me["name"], PORT)
        token = again or facts.get("token") != "yes"
        print("\nOn %s (%s), this will:" % (ssh.target, me["name"]))
        print("  - copy Nightdrive's code to ~/%s/src; the copy of Tasks, Notes, Inbox and Podcasts goes in ~/%s/home" %
              (BASE, BASE))
        if token:
            print("  - make a token with claude setup-token here, and keep it there encrypted with the machine's own "
                  "key (%s)" % CRED)
        print("  - with sudo there: the service %s (as %s, sandboxed, at most %d requests a day), and tailscale "
              "serve on port %d for %s only" % (NAME, user, limit, PORT, owner))
        print("  - sync it with the Hub at %s (%s), joining it again if it synced with another" %
              (cfg["url"], cfg["server"]))
        if not remote.confirm("Go ahead?"):
            print("Nothing changed on %s." % ssh.target)
            return 0
        if not copy(ssh):
            return 1
        tok_path = ""
        if token:
            tok = new_token()
            if not tok:
                print("No token, so nothing more was done. Run this again to try once more.")
                return 1
            tok_path = '${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/%s-token' % NAME
            put(ssh, tok_path, tok + "\n")
        unit_path = "%s/%s/%s.service" % (home, BASE, NAME)
        put(ssh, unit_path, unit(user, home, facts["python"], cfg["url"], cfg["server"], owner, limit))
        env = "TOKEN=%s\nUNIT=%s\nUNIT_NAME=%s\nPORT=%d\nSOCK=%s\nCRED=%s\nBASE=\"$HOME/%s\"\n" % (
            tok_path and '"%s"' % tok_path, shlex.quote(unit_path), NAME, PORT, SOCK, CRED, BASE)
        print("\nWhat needs root on %s (sudo asks there):" % ssh.target)
        code, _, _ = ssh.run(remote.sh(env + ROOT_ON), tty=True)
        if code:
            if tok_path:
                ssh.run(remote.sh('rm -f "%s"' % tok_path))
            print("\nA sudo step didn't go (above). Fix it, then run this again.")
            return code
        print("Waiting for %s to answer…" % url)
        not_yet = wait(url, ssh)
        if not_yet:
            print("\n".join(not_yet))
            return 1
        print("\nAsk Claude runs on the Hub's machine at %s. nightdrive hub setup %s ask off removes it." %
              (url, target))
        print("Its first sync with the Hub goes on there: with much data, the first answers may say it isn't done yet.")
        return 0
    finally:
        ssh.close()


def off(target, ssh=None):
    ssh = ssh or (Local() if target == "here" else remote.Ssh(target))
    try:
        env = "UNIT_NAME=%s\nPORT=%d\nCRED=%s\nBASE=\"$HOME/%s\"\n" % (NAME, PORT, CRED, BASE)
        print("Removing Ask Claude from %s (sudo asks there):" % ssh.target)
        code, _, _ = ssh.run(remote.sh(env + ROOT_OFF), tty=True)
        if code:
            return code
        print("\nRemoved. The token still works until you revoke it: https://claude.ai/settings/claude-code")
        return 0
    finally:
        ssh.close()


def main(where, state, limit=30, again=False):
    if where not in ("here",) and not remote.is_target(where):
        print("Ask Claude goes on the Hub's machine: nightdrive hub setup USER@HOST ask on (or here)",
              file=sys.stderr)
        return 2
    if where != "here":
        why = remote.bad_target(where)
        if why:
            print(why, file=sys.stderr)
            return 2
    return on(where, limit, again) if state == "on" else off(where)
