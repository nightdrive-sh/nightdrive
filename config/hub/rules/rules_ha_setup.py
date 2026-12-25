"""`nightdrive hub setup USER@HOST|here rules ha on|off|update` (#5735): Home Assistant for the rules that run on the Hub's
machine: the service nightdrive-hub-home (home.py), after `rules on` there.

The machine may be a shared one, at work, and a long-lived token has every right of its Home Assistant user. So:
- the token is of a user of its own that isn't an admin: an admin's isn't taken. It can still switch any device, as Home
  Assistant has no finer rights, so the service does only what rules_hub_check.ALLOWED names;
- it goes over ssh into a file of RAM there ($XDG_RUNTIME_DIR, 600), is tried from there, and then encrypted with the
  machine's own key (systemd-creds, /etc/credstore.encrypted) and the file removed. It is never printed, synced or kept
  here;
- the service is a system unit under a user that exists only for it (DynamicUser), its code root's: another program of
  yours there can neither read the token nor change what it is used for. That is why on, off and update need sudo, and
  why nightdrive update only lists the command for newer code.

On looks first (nothing changed there), and tries from there which of this computer's Home Assistant addresses answers
(HA_URLS, without a token), by ha.py's rule: https, or http over the tailnet. This computer's own localhost is tried only
when the Hub is here too: on another machine that name is another one's port, which any user there could be listening on
for the token. It says what it will do and asks. One another person has set up there isn't replaced.
Off: the unit, the code and the token's file gone; the token is deleted in Home Assistant by its user.
"""
import getpass
import os
import re
import shlex
import signal
import sys
import urllib.parse

import rules_setup as rs

ask, remote, remind_hub, settings = rs.ask, rs.remote, rs.remind_hub, rs.settings
NAME = "nightdrive-hub-home"
CODE = "/usr/local/lib/" + NAME
UNIT = "/etc/systemd/system/%s.service" % NAME
CRED = "/etc/credstore.encrypted/%s.ha-token" % NAME
STAGE = rs.BASE + "/home-new"               # under the user's home there, until sudo has copied it
TOKEN = '${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/%s-token' % NAME
HA_LIB = "plugins/home-assistant/lib"
# All the service runs from: rules_ha_setup_test.py starts it with nothing else
FILES = [f for f in rs.FILES if not f.endswith("/server.py")] + [
    "config/hub/rules/home.py", "config/hub/rules/ha.py"] + [
    HA_LIB + "/%s.py" % n for n in ("api", "network", "opens", "presence", "ws")]
LOOPBACK = re.compile(r"localhost|127\.[0-9.]+|::1|0\.0\.0\.0", re.I)

HOW = """
Make the Hub a user of its own in Home Assistant, so that its token can do as little as possible:
  1. Settings › People › Users › Add user: a name (Nightdrive Hub) and a password; Administrator off, and
     "Can only log in from the local network" off.
  2. Sign in as that user (a private window), open its profile (its name, bottom left) › Security › Long-lived access
     tokens › Create token, and copy it."""

# Read only: which address answers from there as Home Assistant (its API says 401 without a token), and with a token's
# file what the token is. After network.py's own text, whose rule says where a plain http address may go
PROBE = r'''
def _ask(url, path, tok=None):
    import urllib.error, urllib.request
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    p = urllib.parse.urlsplit(url)
    to = (url, None) if p.scheme == "http" and p.hostname in ("127.0.0.1", "::1", "localhost") else route(url, None)
    if to is None:
        return "no way"
    head = dict({"Host": to[1]} if to[1] else {}, **({"Authorization": "Bearer " + tok} if tok else {}))
    try:
        req = urllib.request.Request(to[0].rstrip("/") + path, headers=head)
        with urllib.request.build_opener(Stay).open(req, timeout=8) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return type(e).__name__

import sys
if sys.argv[1] == "token":
    tok = open(sys.argv[2]).read().strip()
    print("token=%s" % _ask(sys.argv[3], "/api/", tok))
    print("admin=%s" % _ask(sys.argv[3], "/api/config/automation/config/nightdrive-admin-check", tok))
else:
    for n, u in enumerate(sys.argv[2:]):
        print("ha%d=%s" % (n, _ask(u, "/api/")))
'''

ROOT = r"""
set -e
trap '[ -z "$TOKEN" ] || rm -f "$TOKEN"; rm -rf "$STAGE"' EXIT
if [ -n "$TOKEN" ]; then
    echo "== sudo systemd-creds encrypt   (the token, with this machine's key, into /etc/credstore.encrypted)"
    sudo mkdir -p -m 700 /etc/credstore.encrypted
    sudo systemd-creds encrypt --name=ha-token "$TOKEN" "$CRED"
    rm -f "$TOKEN"
fi
echo "== sudo cp   (the service's code to $CODE, root's)"
sudo rm -rf "$CODE.new"
sudo cp -R "$STAGE" "$CODE.new"
sudo rm -f "$CODE.new/unit"
sudo chown -R root:root "$CODE.new"
sudo chmod -R u=rwX,go=rX "$CODE.new"
sudo rm -rf "$CODE"
sudo mv "$CODE.new" "$CODE"
if [ -f "$STAGE/unit" ]; then
    echo "== sudo install $NAME.service; systemctl enable"
    sudo install -m 644 -o root -g root "$STAGE/unit" "$UNIT"
    sudo systemctl daemon-reload
    sudo systemctl enable "$NAME.service"
fi
echo "== sudo systemctl restart $NAME"
sudo systemctl restart "$NAME.service"
"""

ROOT_OFF = r"""
echo "== sudo systemctl disable --now $NAME; its unit, code and the token's file removed"
sudo systemctl disable --now "$NAME.service" 2>/dev/null
sudo rm -f "$UNIT" "$CRED" || exit 1
sudo rm -rf "$CODE" "$CODE.new" || exit 1
sudo systemctl daemon-reload
"""


def unit(python, hub, hub_id, service, url):
    cmd = " ".join(shlex.quote(w).replace("%", "%%") for w in (
        python, "-I", CODE + "/config/hub/rules/home.py", "--hub", hub, "--hub-id", hub_id, "--service", service,
        "--ha", url))
    return """[Unit]
Description=Nightdrive Hub's rules on Home Assistant while the computer is off
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
DynamicUser=yes
Environment=HOME=/
ExecStart=%s
LoadCredentialEncrypted=ha-token:%s
UMask=0077
Restart=on-failure
RestartSec=10
ProtectSystem=strict
ProtectHome=yes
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
ProtectProc=invisible
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6 AF_NETLINK
MemoryMax=256M
TasksMax=32

[Install]
WantedBy=multi-user.target
""" % (cmd, CRED)


def env():
    return "NAME=%s\nCODE=%s\nUNIT=%s\nCRED=%s\nSTAGE=\"$HOME/%s\"\n" % (NAME, CODE, UNIT, CRED, STAGE)


def urls():
    """This computer's addresses for Home Assistant (the plugin's config), as they may go there."""
    conf = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    try:
        with open(os.path.join(conf, "nightdrive/home-assistant")) as f:
            line = next((ln for ln in f if ln.strip().startswith("HA_URLS=")), "")
        found = " ".join(shlex.split(line.partition("=")[2])).split()
    except (OSError, ValueError):
        return []
    return [u for u in found if re.fullmatch(r"https?://[A-Za-z0-9._\[\]:-]+(/[A-Za-z0-9._/-]*)?", u)]


def probe(ssh, python, *args):
    """PROBE there → {key: value}. args: words for it, "$TOKEN…" among them opened by that shell."""
    with open(rs.REPO / HA_LIB / "network.py") as f:
        text = f.read() + PROBE
    words = " ".join('"%s"' % a if a == TOKEN else shlex.quote(a) for a in args)
    _, out, _ = ssh.run("sh -s", input="%s -I - %s <<'NIGHTDRIVE_END'\n%s\nNIGHTDRIVE_END\n" % (
        shlex.quote(python), words, text))
    return {k: remote.clean(v) for k, v in (ln.split("=", 1) for ln in out.splitlines() if "=" in ln)}


def look(ssh, cfg):
    """(facts, fixes): rules_setup's, and what this service needs beyond them."""
    facts, fixes = rs.look(ssh, cfg)
    if fixes:
        return facts, fixes
    _, out, _ = ssh.run("sh -s", input=ask.PROBE + "sed -n '%s; %s' %s 2>/dev/null\n" % (
        "s/^ExecStart=.*--service \\([0-9a-f]*\\) .*/home=\\1/p", "s/^ExecStart=.*--hub-id \\([^ ]*\\) .*/homehub=\\1/p", UNIT))
    got = [ln.split("=", 1) for ln in out.splitlines() if "=" in ln]
    facts.update((k, remote.clean(v)) for k, v in got if k in ("systemd", "creds"))
    facts["unit"] = next((v for k, v in reversed(got) if k == "home" and re.fullmatch("[0-9a-f]+", v)), "")
    facts["unit_hub"] = next((remote.clean(v) for k, v in reversed(got) if k == "homehub"), "")
    if not facts["systemd"].isdigit() or int(facts["systemd"]) < 250 or facts.get("creds") != "yes":
        fixes.append("systemd-creds of systemd 250 or newer, which encrypts the token, isn't there")
    if not facts["python"].startswith("/usr/"):
        fixes.append("Its Python (%s) isn't the system's, which the service runs with: sudo dnf install python3" %
                     facts["python"])
    return facts, fixes


def answering(ssh, facts, here):
    """The first of the addresses that answers there as Home Assistant, or None, each said. here: the Hub's machine is
    this one, whose localhost the addresses mean."""
    tried = [u for u in urls() if here or not LOOPBACK.fullmatch(urllib.parse.urlsplit(u).hostname or "")]
    if not tried:
        return None
    got = probe(ssh, facts["python"], "find", *tried)
    for n, u in enumerate(tried):
        code = got.get("ha%d" % n, "?")
        if code == "401":
            return u
        print("  %s: %s" % (u, "plain http, only over the tailnet from there" if code == "no way" else
                            "no Home Assistant there (%s)" % code))
    return None


def token(ssh, facts, url):
    """The token asked for and put there, tried → True. The file is gone when it isn't good."""
    print(HOW)
    try:
        tok = getpass.getpass("\nPaste the token (not shown): ").strip()
    except EOFError:
        tok = ""
    if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{20,2000}", tok):
        print("That isn't a token, so nothing more was done.", file=sys.stderr)
        return False
    ask.put(ssh, TOKEN, tok + "\n")
    got = probe(ssh, facts["python"], "token", TOKEN, url)
    why = None
    if got.get("token") == "401":       # it says no more, and the tailnet isn't a local network to it
        why = ("Home Assistant doesn't take that token (401). Either its user has \"Can only log in from the local "
               "network\" on, which refuses the Hub over Tailscale too: turn it off (Settings › People › Users), the same "
               "token then works. Or the token wasn't copied whole: it is shown only once, so make a new one.")
    elif got.get("token") != "200":
        why = "Home Assistant doesn't take that token (%s)." % got.get("token", "no answer")
    elif got.get("admin") == "404":
        why = ("That token's user is an administrator, who can do anything in Home Assistant, and it would lie on %s. "
               "Make it as a user who isn't (above)." % facts["me"]["name"])
    elif got.get("admin") != "401":
        why = "Couldn't tell whether that token's user is an administrator (%s)." % got.get("admin", "no answer")
    if why:
        print(why + " Nothing was changed there.", file=sys.stderr)
    return not why


def clean(ssh):
    """The token's file and the copied code gone from there, whatever stopped this."""
    try:
        gone = not ssh.run(remote.sh('rm -f "%s"; rm -rf "$HOME/%s"' % (TOKEN, STAGE)))[0]
    except RuntimeError:            # SshError too
        gone = False
    if not gone:
        print("The token may still be on %s: remove $XDG_RUNTIME_DIR/%s-token there, or delete the token in Home "
              "Assistant." % (ssh.target, NAME), file=sys.stderr)


def put_there(ssh, facts, new_token, unit_text):
    """The code and the unit there, by its sudo → whether the service runs."""
    unpack = 'umask 077; d="$HOME/%s"; rm -rf "$d" && mkdir -p "$d" && tar -xf - -C "$d"' % STAGE
    error = remote.send(ssh, rs.REPO, FILES, unpack)
    if error is not None:
        print("Couldn't copy the service's code to %s: %s" % (ssh.target, error), file=sys.stderr)
        return False
    if unit_text:
        ask.put(ssh, "$HOME/%s/unit" % STAGE, unit_text)
    print("\nWhat needs root on %s (sudo asks there):" % ssh.target)
    code, _, _ = ssh.run(remote.sh(env() + ("TOKEN=\"%s\"\n" % TOKEN if new_token else "TOKEN=\n") + ROOT), tty=True)
    if code:
        print("\nA sudo step didn't go (above). Fix it, then run this again.", file=sys.stderr)
        return False
    if ssh.run(remote.sh("sleep %s; systemctl is-active --quiet %s" % (rs.SETTLE, NAME)))[0]:
        print("It doesn't stay running. Its log there: sudo journalctl -u %s -n 30" % NAME, file=sys.stderr)
        return False
    return True


def told(service, sync):
    """service.json's word of the service (None: none) here and on the Hub."""
    s = remind_hub.service()
    s = dict(s, ha={"service": service, "code": rs.code_time(FILES)}) if service else {
        k: v for k, v in s.items() if k != "ha"}
    rs.write_service(s)
    remind_hub.refresh()
    if sync and not rs.sync_now():
        print("Done there, but the Hub hasn't heard of it yet: nightdrive hub sync", file=sys.stderr)
        return 1
    return 0


def on(target, again, ssh, sync, update):
    cfg = settings.load_config()
    if sync and not rs.sync_now():
        print("This computer doesn't reach the Hub now, so nothing was changed.", file=sys.stderr)
        return 1
    s = remind_hub.service()
    if not remind_hub.on() or not s.get("rules") or not rs.same_place(s, target):
        print("The rules' service first, on that machine: nightdrive hub setup %s rules %s" % (
            target, "update" if remind_hub.on() and rs.same_place(s, target) else "on"), file=sys.stderr)
        return 1
    print("Looking at %s (nothing is changed there yet)…" % ssh.target)
    facts, fixes = look(ssh, cfg)
    if fixes:
        print("Before Home Assistant can go on %s:" % ssh.target)
        for line in fixes:
            print("  - There: " + line)
        return 1
    ha = s.get("ha") if isinstance(s.get("ha"), dict) else {}
    same = bool(facts["unit"]) and facts["unit"] == ha.get("service")
    if update and not same:
        print("Its service isn't there: nightdrive hub setup %s rules ha on" % target, file=sys.stderr)
        return 1
    if facts["unit"] and not same and facts["unit_hub"] != cfg["server"]:
        print("%s already has %s, for another Hub: maybe another person's. If it is yours: nightdrive hub setup %s rules "
              "ha off, then this again." % (ssh.target, NAME, target), file=sys.stderr)
        return 1
    url = None if update else answering(ssh, facts, target == "here")
    if not update and not url:
        print("No address of Home Assistant's answers that machine%s. It needs https, or Tailscale on Home Assistant's "
              "machine; one on the Hub's own machine needs https." % ("" if urls() else " (this computer has none: nightdrive plugins install home-assistant)"))
        return 1
    new, service = not update and (again or not same), facts["unit"] if same else os.urandom(8).hex()
    print("\nOn %s (%s), this will, with sudo there:" % (ssh.target, facts["me"]["name"]))
    print("  - copy the service's code (%d files) to %s, root's" % (len(FILES), CODE))
    if new:
        print("  - ask you for a token of Home Assistant's, of a user that isn't an administrator, and keep it there "
              "encrypted with the machine's own key (%s)" % CRED)
    if not update:
        print("  - start %s, under a user of its own: it runs the rules marked for the Hub that need Home Assistant, at "
              "%s" % (NAME, url))
        print("  - it turns devices on and off, dims, closes, locks and runs scenes, as those rules say; it unlocks and "
              "opens nothing and runs no command")
    if not remote.confirm("Go ahead?"):
        print("Nothing changed on %s." % ssh.target)
        return 0
    text = None if update else unit(facts["python"], cfg["url"], cfg["server"], service, url)
    done, was = False, {}
    try:
        for sig in (signal.SIGHUP, signal.SIGTERM):     # the terminal closed: as Ctrl-C, so the token is cleaned away
            was[sig] = signal.signal(sig, signal.default_int_handler)
        if new and not token(ssh, facts, url):
            return 1
        done = put_there(ssh, facts, new, text)
    finally:                # a lost connection and Ctrl-C too
        if not done:
            clean(ssh)
        for sig, handler in was.items():
            signal.signal(sig, handler)
    if not done:
        return 1
    if told(service, sync):
        return 1
    print("\n%s" % ("The service has this computer's code now." if update else
                    "Rules marked for the Hub reach Home Assistant from there. nightdrive hub setup %s rules ha off removes "
                    "it." % target))
    return 0


def off(target, ssh, sync):
    if sync:
        rs.sync_now(quiet=True)
    _, out, _ = ssh.run(remote.sh("sed -n 's/^ExecStart=.*--service \\([0-9a-f]*\\) .*/\\1/p' %s 2>/dev/null" % UNIT))
    ha = remind_hub.service().get("ha")
    known = ha.get("service") if isinstance(ha, dict) else None
    if out.strip() and out.strip() != known and not remote.confirm(
            "The %s on %s isn't the one your Hub uses: maybe another person's. Remove it?" % (NAME, ssh.target)):
        print("Nothing changed on %s." % ssh.target)
        return 0
    print("Removing Home Assistant's part from %s (sudo asks there):" % ssh.target)
    code, _, _ = ssh.run(remote.sh(env() + ROOT_OFF), tty=True)
    if code:
        print("It didn't go (above), so it is still on.", file=sys.stderr)
        return code
    if isinstance(ha, dict) and (rs.same_place(remind_hub.service(), target) or ha.get("service") == out.strip()):
        code = told(None, sync)
    print("Removed. The token still works until you delete it in Home Assistant, as its user: profile › Security › "
          "Long-lived access tokens (or delete the user).")
    return code


def main(where, state, again=False, ssh=None, sync=True):
    ssh = ssh or (ask.Local() if where == "here" else remote.Ssh(where))
    try:
        if state == "off":
            return off(where, ssh, sync)
        return on(where, again, ssh, sync, state == "update")
    except RuntimeError as e:           # SshError too
        print(e, file=sys.stderr)
        return 1
    finally:
        ssh.close()
