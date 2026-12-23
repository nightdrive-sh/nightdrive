"""`nightdrive hub setup`: a Hub for this person, set up from Nightdrive (#4330).

    nightdrive hub setup                  asks where the Hub goes
    nightdrive hub setup here [--port N] [--owner LOGIN]
    nightdrive hub setup URL              join a Hub that runs already (as `hub join URL`)
    nightdrive hub setup USER@HOST [--port N] [--owner LOGIN]   the Hub on another Linux machine over ssh (remote.py)

"here" checks Tailscale first (installed, tailscaled running, logged in, MagicDNS and HTTPS certificates), naming
every fix in a line and stopping; then fetches the Hub's code (GitHub's commit HUB_REF, or the checkout in HUB_FROM),
says which it is, runs its
install-server.sh, which does only what isn't done yet, and joins this computer to the Hub it serves. A Hub that
answers here already and a computer joined to it are left as they are, so running it again does nothing new.

Tailscale's own steps need sudo (tailscale up, tailscale serve of a Unix socket): they are printed for the person to
run in their terminal, never run from here.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import settings  # noqa: E402

REPO = "https://github.com/nightdrive-sh/nightdrive-hub"
# The Hub's code a new Hub runs: this commit, never whatever the repo's default branch has now, as install-server.sh
# runs right before the sudo steps (#4349). Moved by hand with Nightdrive's releases (release-pins warns when HUB_TAG
# isn't the Hub's newest tag); HUB_TAG is its release tag, empty while the Hub has none.
HUB_REF = "bdbc1ac929a620b275d5cc455d033d39550912fd"
HUB_TAG = ""
PORT = 8470                 # install-server.sh's own default: 443 is often a web server's already
ADMIN_DNS = "https://login.tailscale.com/admin/dns"
CHECK_TIMEOUT = 15          # seconds for the Hub's first answer through tailscale serve (it gets a certificate)


def src_dir():
    """Where the fetched code is kept between runs, so a second setup only pulls."""
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(Path.home(), ".local/share")
    return Path(data) / "nightdrive" / "hub-src"


def tailscale():
    """(fixes, me): the lines that say what to do before a Hub can go on this computer (empty when nothing), and
    {"name": this machine's MagicDNS name, "tagged": bool} once Tailscale is up."""
    if not shutil.which("tailscale"):
        return (["Tailscale isn't installed: sudo dnf install tailscale (or tailscale.com/download), "
                 "then sudo systemctl enable --now tailscaled"], None)
    r = subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=15)
    return read_status(r.stdout)


def read_status(text):
    """tailscale() for `tailscale status --json`'s output, here or another machine's (remote.py)."""
    try:
        st = json.loads(text)
    except ValueError:
        st = None
    if not isinstance(st, dict):
        # The CLI is there but tailscaled doesn't answer: "failed to connect to local tailscaled"
        return (["Tailscale's service isn't running: sudo systemctl enable --now tailscaled, "
                 "then sudo tailscale up"], None)
    fixes = []
    if st.get("BackendState") != "Running":
        # NeedsLogin, NeedsMachineAuth, Stopped (tailscale down): up logs in or connects again
        fixes.append("Tailscale isn't logged in here: sudo tailscale up, and log in at the address it shows")
        return fixes, None
    me = st.get("Self") or {}
    name = me.get("DNSName")
    name = name.rstrip(".") if isinstance(name, str) else ""
    if not name:
        fixes.append("Your tailnet has no MagicDNS names: turn MagicDNS on at %s" % ADMIN_DNS)
    elif not DNS_NAME.match(name):
        # It goes into the Hub's URL and is printed: from another machine (remote.py) it is that machine's word
        fixes.append("Tailscale's name for it isn't a DNS name: %r" % name)
        name = ""
    if not st.get("CertDomains"):
        fixes.append("Your tailnet has no HTTPS certificates: turn on HTTPS Certificates at %s" % ADMIN_DNS)
    return fixes, {"name": name, "tagged": bool(me.get("Tags"))}


# A MagicDNS name: labels of letters, digits and hyphens, at least two of them
DNS_NAME = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$")


def answers(url):
    """The Hub's id when a Hub answers at url, else None."""
    hub = hubclient.Client(url, timeout=CHECK_TIMEOUT)
    try:
        return hub.info()["server"]
    except (hubclient.Offline, hubclient.HubError, OSError, KeyError):
        return None
    finally:
        hub.close()


def git(src, *args):
    """git in src, captured; a missing repo fails instead of asking a login, and no git fails as git would."""
    cmd = ["git", "-C", str(src)] + list(args)
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except OSError as e:
        return subprocess.CompletedProcess(cmd, 127, "", "git: %s" % e)


def label():
    """What the pinned code is called: "Nightdrive Hub v0.1.0 (317366c01229)", or the commit alone without a tag."""
    return "Nightdrive Hub %s(%s)" % (HUB_TAG + " " if HUB_TAG else "", HUB_REF[:12])


def update_hint():
    """A Hub that runs already is left as it is, its code too (#4685): how to give it the code this Nightdrive pins."""
    return ("Its code isn't updated by setup. To run %s there: docs/hub.md › Updating the Hub (commit %s)."
            % (label(), HUB_REF))


def fetch():
    """(checkout, what it is) for the code whose install-server.sh runs: HUB_FROM's, or GitHub's commit HUB_REF,
    fetched into src_dir() (only the missing objects when it was fetched before) and checked out there, with nothing
    else left in the folder. Raises RuntimeError with what went wrong."""
    own = os.environ.get("HUB_FROM")
    if own:
        src = Path(own).expanduser().resolve()
        if not (src / "install-server.sh").is_file():
            raise RuntimeError("HUB_FROM=%s has no install-server.sh: it should be a checkout of nightdrive-hub" % own)
        return src, "Nightdrive Hub from %s (HUB_FROM%s)" % (src, own_commit(src))
    src = src_dir()
    src.mkdir(parents=True, exist_ok=True)
    # Fetched by its commit from REPO itself, not a remote's branch: an earlier clone's origin and branches are moot
    steps = ([] if (src / ".git").is_dir() else [("init", "-q")]) + [
        ("fetch", "-q", "--depth", "1", REPO, HUB_REF),
        ("checkout", "-q", "--force", "--detach", "FETCH_HEAD"),
        ("clean", "-q", "-f", "-d", "-x")]
    for step in steps:
        r = git(src, *step)
        if r.returncode:
            raise RuntimeError("Couldn't get the Hub's code (%s) from %s: %s\nWith a checkout of your own: "
                               "HUB_FROM=DIR nightdrive hub setup …" % (HUB_REF[:12], REPO,
                                                                         (r.stderr or r.stdout).strip()))
    head = git(src, "rev-parse", "HEAD").stdout.strip()
    if head != HUB_REF:
        raise RuntimeError("The Hub's code in %s is %s, not the pinned %s: remove the folder and run this again"
                           % (src, head[:12] or "?", HUB_REF[:12]))
    return src, label()


def own_commit(src):
    """", commit 1234abcd5678" (with ", and changes not committed") for a git checkout, else ""."""
    head = git(src, "rev-parse", "HEAD")
    if head.returncode:
        return ""
    dirty = git(src, "status", "--porcelain", "--untracked-files=no").stdout.strip()
    return ", commit %s%s" % (head.stdout.strip()[:12], ", and changes not committed" if dirty else "")


def install(src, port, owner):
    """Runs install-server.sh, its steps shown as they come. Its exit code."""
    cmd = ["bash", str(src / "install-server.sh"), "--port", str(port)] + (["--owner", owner] if owner else [])
    print("Running %s\n" % " ".join(cmd))
    sys.stdout.flush()
    return subprocess.run(cmd, cwd=str(src)).returncode


def join(url, installed=False):
    """Joins url as `hub join URL`. installed: setup has just put the Hub there, so a changed id at a known address is
    that new Hub and needs no question (#4348)."""
    import argparse
    import cli
    return cli.cmd_join(argparse.Namespace(url=url, no_timer=False, yes=installed))


def here(port=None, owner=None):
    fixes, me = tailscale()
    if fixes:
        print("Before the Hub can go on this computer:")
        for line in fixes:
            print("  - " + line)
        print("Then run nightdrive hub setup here again.")
        return 1
    cfg = settings.load_config()
    if port is None:
        # Joined to this machine's Hub on another port: that is the Hub, not a second one
        joined = urlsplit(cfg["url"]) if cfg else None
        port = joined.port if joined and joined.hostname == me["name"] and joined.port else PORT
    # NIGHTDRIVE_HUB_SETUP_URL: the tests' Hub, which serves plain HTTP on 127.0.0.1 (no tailscale serve there)
    url = os.environ.get("NIGHTDRIVE_HUB_SETUP_URL") or "https://%s:%d" % (me["name"], port)
    if answers(url):
        if cfg and cfg["url"].rstrip("/") == url:
            print("Already set up: the Hub runs here at %s, and this computer is joined to it." % url)
            print("Nothing to do. (nightdrive hub status shows its last sync.)")
            print(update_hint())
            return 0
        print("The Hub runs here already, at %s." % url)
        print(update_hint())
        return join(url)
    if me["tagged"] and not owner:
        print("This computer is tagged in Tailscale, so it has no user to let in: say whose Hub it is with "
              "nightdrive hub setup here --owner you@example.com")
        return 1
    try:
        src, what = fetch()
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1
    print("The Hub's code: " + what)
    code = install(src, port, owner)
    if code:
        print("\nThe Hub's install stopped (above). Fix what it says, then run nightdrive hub setup here again.")
        return code
    if not answers(url):
        # install-server.sh ends without an error when it printed a sudo step (tailscale serve, which only root may
        # do for a Unix socket): until that is run, nothing answers on the tailnet
        print("\nThe Hub doesn't answer at %s yet: run the sudo line above in your terminal, then nightdrive hub "
              "setup here again." % url)
        return 1
    print()
    return join(url, installed=True)


def ask():
    """Where the Hub goes, asked in the terminal: "here", a URL, or None (told what to do elsewhere)."""
    print("Where does your Hub go?\n"
          "  1  This computer\n"
          "  2  Another computer that runs one already (you have its address)\n"
          "  3  Another Linux computer, not set up yet (over ssh)")
    choice = input("1, 2 or 3: ").strip()
    if choice == "1":
        return "here"
    if choice == "2":
        # Empty: looked for in the tailnet, as `hub join` without an address does (find.py)
        url = input("The Hub's address (https://…; Enter to look for it in your tailnet): ").strip()
        if url:
            return url
        import find
        return find.pick()
    if choice == "3":
        # Over ssh (remote.py); with Nightdrive there, its own setup here does the same
        target = input("Its ssh login, USER@HOST (on a Nightdrive computer, nightdrive hub setup here there "
                       "does it too): ").strip()
        if target and "@" not in target and "://" not in target:
            target = "ssh:" + target            # a Host from ~/.ssh/config
        return target or None
    print("Nothing chosen.")
    return None


def main(a):
    where = a.where
    if where is None:
        if not sys.stdin.isatty():
            print("Where does the Hub go? nightdrive hub setup here (this computer), or nightdrive hub setup URL "
                  "(a Hub that runs already)", file=sys.stderr)
            return 2
        try:
            where = ask()
        except EOFError:
            where = None
        if where is None:
            return 0
    if where == "here":
        return here(a.port, a.owner)
    import remote
    if remote.is_target(where):
        return remote.setup_there(where, a.port, a.owner)
    if a.port or a.owner:
        print("--port and --owner are for a Hub set up here or over ssh (here, USER@HOST)", file=sys.stderr)
        return 2
    return join(where.rstrip("/"))
