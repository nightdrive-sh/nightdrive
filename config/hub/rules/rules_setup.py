"""`nightdrive hub setup USER@HOST|here rules on|off|update` (#5733): the reminders' and the rules' service on the Hub's
machine, put there Ask's way (../ask/install.py) but smaller: a user service with no port, no secret and no sudo. The
rules that need Home Assistant are another's: rules_ha_setup.py (`rules ha on|off|update`).

On: it looks first (nothing changed there): the machine as `hub setup` wants it (remote.py's probe), python3-cryptography
for its Python, which encrypts what goes to the phone, and the Hub this computer syncs with answering that machine by
its id. It says what it will do and asks; after a yes:
  - copies the few files the service runs (FILES) to ~/.local/share/nightdrive/hub-rules/src there;
  - the user unit nightdrive-hub-rules, enabled and started (the Hub keeps the user's services running there);
  - service.json in the collection `remind` here (config/signals/remind_hub.py), synced: every computer puts its
    reminders and phones there from then on. It says how new the code is and where this ran from, for update.
Each service has an id of its own, in its unit and in service.json: the one named there tells, any other is silent. So
`on` for another machine moves it, even when the old one can't be reached.
Off: the unit and its folder gone, and every file of the collection with service.json, here and on the Hub; those stay
when it is another machine's service that they name.

Update brings a newer code there: `rules update` by hand, and `nightdrive update` by itself (ssh in BatchMode), where this
computer knows the address from its user or its Hub (remote.known); else it says the command. The
age of the code is its newest commit's time, so a computer on stable never takes a newer one back.

    rules_setup.py pending  exit 1 when the service's code is older than this checkout's (no network: service.json), else 0
    rules_setup.py run      update it without asking; on failure exit 1 and, as stdout's one line, the command that does
                            it by hand (nightdrive update lists it as a missed step)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for d in ("config/hub/lib", "config/hub/ask", "config/signals"):
    sys.path.insert(0, str(REPO / d))
# For rules_ha_setup, imported below only when needed: nightdrive update starts this with python3 -I, which leaves the
# script's own folder out (#6038). Last, as ask/ has a server.py too
sys.path.append(str(HERE))
import remind_hub  # noqa: E402
import install as ask  # noqa: E402  (Ask's: Local, put)
import remote  # noqa: E402
import settings  # noqa: E402
import setup  # noqa: E402

phones = remind_hub.phones
NAME = "nightdrive-hub-rules"
BASE = ".local/share/nightdrive/hub-rules"           # relative to the user's home there
UNIT = ".config/systemd/user/%s.service" % NAME
# All the service runs from: rules_test.py starts it with nothing else
FILES = ["config/hub/rules/server.py", "config/hub/rules/shelf.py", "config/hub/rules/runner.py",
         "config/hub/rules/due.py", "config/hub/rules/crossings.py", "config/hub/lib/client.py", "config/companion/lib/phones.py",
         "config/companion/lib/webpush.py", "config/signals/fill.py", "config/signals/rules_hub_check.py",
         "config/signals/rules_match.py", "config/signals/rules_rate.py", "config/signals/rules_time.py",
         "config/signals/wire.py"]
RULES = 2               # service.json's word of the rules the service knows (rules_hub.py): 1 #5735's, 2 also those on a location (#5736)

# Read only: the service there already, python3-cryptography for the Python that will run it, and what the Hub's address answers there
PROBE = r"""
echo "home=$HOME"
sed -n 's/^ExecStart=.*--service \([0-9a-f]*\).*/service=\1/p' "$HOME/.config/systemd/user/nightdrive-hub-rules.service" 2>/dev/null
"$PY" -c 'import cryptography' 2>/dev/null && echo crypto=yes || echo crypto=no
"$PY" - "$URL" <<'END'
import json, sys, urllib.error, urllib.request
try:
    with urllib.request.urlopen(sys.argv[1] + "/v1/info", timeout=15) as r:
        print("hub=%s" % json.load(r).get("server"))
except urllib.error.HTTPError as e:
    print("huberror=%d" % e.code)
except Exception as e:
    print("huberror=%s" % type(e).__name__)
END
"""


def unit(base, python, hub, hub_id, service):
    return """[Unit]
Description=Nightdrive Hub's reminders and rules while the computer is off
After=network-online.target

[Service]
ExecStart=%s -I %s/src/config/hub/rules/server.py --hub %s --hub-id %s --service %s
UMask=0077
NoNewPrivileges=yes
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
""" % (python, base, hub, hub_id, service)


def code_time(files=None):
    """The Unix time of the newest commit to files (FILES) in this checkout, 0 when git can't say."""
    r = setup.git(str(REPO), "log", "-1", "--format=%ct", "--", *(files or FILES))
    try:
        return int(r.stdout.strip()) if r.returncode == 0 else 0
    except ValueError:
        return 0


def look(ssh, cfg):
    import shlex
    facts = remote.probe(ssh)
    fixes, me = remote.fixes_there(facts)
    facts["me"] = me
    if fixes:
        return facts, fixes
    _, out, _ = ssh.run("sh -s", input="PY=%s\nURL=%s\n%s" % (shlex.quote(facts["python"]), shlex.quote(cfg["url"]),
                                                               PROBE))
    facts.update((k, remote.clean(v)) for k, v in (ln.split("=", 1) for ln in out.splitlines() if "=" in ln))
    if facts.get("crypto") != "yes":
        fixes.append("No cryptography for its Python, which encrypts what goes to your phone: sudo dnf install "
                     "python3-cryptography (apt install python3-cryptography)")
    if facts.get("huberror") == "403":
        fixes.append("The Hub at %s doesn't let that machine in%s" %
                     (cfg["url"], ": it is tagged in Tailscale, so it is nobody's" if me and me.get("tagged") else ""))
    elif facts.get("hub") != cfg["server"]:
        fixes.append("The Hub this computer syncs with (%s) doesn't answer that machine (%s)" %
                     (cfg["url"], "another Hub does" if facts.get("hub") else facts.get("huberror") or "?"))
    return facts, fixes


def copy_code(ssh):
    # A folder of this run's own ($$): two computers updating at once don't remove each other's half-unpacked files
    unpack = ('umask 077; d="$HOME/%s/src"; n="$d.new.$$"; rm -rf "$n" && mkdir -p "$n" && tar -xf - -C "$n" && '
              'rm -rf "$d" && mv "$n" "$d"' % BASE)
    error = remote.send(ssh, REPO, FILES, unpack)
    if error is not None:
        print("Couldn't copy the service's code to %s: %s" % (ssh.target, error), file=sys.stderr)
    return error is None


def systemctl(ssh, command, what):
    """command there; False, said, when it failed."""
    code, _, err = ssh.run(remote.sh(command))
    if code:
        print("Couldn't %s %s there: %s" % (what, NAME, remote.clean(err.strip())), file=sys.stderr)
    return code == 0


# Running a moment after its start: a Python that stops at an import is restarted every 10 s, so is-active alone right
# after the start would say it runs
RUNS = "systemctl --user restart %s && sleep %s && systemctl --user is-active --quiet %s"
SETTLE = os.environ.get("NIGHTDRIVE_HUB_RULES_SETTLE") or "3"


def restart(ssh):
    if systemctl(ssh, RUNS % (NAME, SETTLE, NAME), "start"):
        return True
    print("Its log there: journalctl --user -u %s -n 30" % NAME, file=sys.stderr)
    return False


def stamp(where, machine, hub, service):
    return {"on": True, "hub": hub, "service": service, "code": code_time(), "rules": RULES,
            "setup": {"where": where, "from": phones.host(), "machine": machine}}


def setup_of(s):
    return s.get("setup") if isinstance(s.get("setup"), dict) else {}


def place(s):
    """The service's machine for a person: the address it was set up at, or its name when that was "here" elsewhere."""
    known = setup_of(s)
    if known.get("where") == "here" and known.get("from") != phones.host():
        return remote.clean(str(known.get("machine") or known.get("from") or "another machine"))
    return remote.clean(str(known.get("where") or "another machine"))


def same_place(s, target):
    known = setup_of(s)
    return known.get("where") == target and (target != "here" or known.get("from") == phones.host())


def write_service(data):
    return phones.write(os.path.join(remind_hub.folder(), "service.json"), data)


def sync_now(quiet=False):
    """→ whether the reminders' files here and on the Hub are the same now: the command's exit code is 0 for a Hub out of
    reach too, as the changes wait."""
    r = subprocess.run([sys.executable, str(REPO / "config/hub/lib/cli.py"), "sync", "--only", "remind", "--wait", "20",
                        "--json"], capture_output=True, text=True)
    try:
        st = json.loads(r.stdout)
    except ValueError:              # another sync of them ran all the while, or it failed
        st = {"error": r.stderr.strip() or "another sync is running"}
    if st.get("state") != "ok" and not quiet:
        print(remote.clean(str(st.get("error") or "the sync failed")), file=sys.stderr)
    return st.get("state") == "ok"


def on(target, ssh=None, sync=True):
    cfg = settings.load_config()
    st = settings.read_json(settings.status_file(), {}) or {}
    if not cfg or not cfg.get("server") or st.get("state") == "hub_changed":
        print("Join the Hub first (nightdrive hub setup or join): your reminders go there through it.", file=sys.stderr)
        return 1
    ssh = ssh or (ask.Local() if target == "here" else remote.Ssh(target))
    try:
        print("Looking at %s (nothing is changed there yet)…" % ssh.target)
        try:
            facts, fixes = look(ssh, cfg)
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        if fixes:
            print("Before your reminders can go on %s:" % ssh.target)
            for line in fixes:
                print("  - There: " + line)
            return 1
        # First, so that one set up on another computer just now is known here too, and this one's word gets there
        if sync and not sync_now():
            print("This computer doesn't reach the Hub now, so nothing was changed: try again once nightdrive hub sync "
                  "works.", file=sys.stderr)
            return 1
        old, machine = remind_hub.service() if remind_hub.on() else {}, facts["me"]["name"]
        # The one told by service.json keeps its id: were its start to fail now, no service would have the named one.
        # By the id in its unit: another user's on the same machine is another service
        same = bool(old) and bool(facts.get("service")) and facts["service"] == old.get("service")
        moves = bool(old) and not same and not same_place(old, target)
        service = facts["service"] if same else os.urandom(8).hex()
        print("\nOn %s (%s), this will:" % (ssh.target, machine))
        if moves:
            print("  - take over from %s, which tells nothing after this" % place(old))
        print("  - copy the service's code (%d files) to ~/%s" % (len(FILES), BASE))
        print("  - start %s (a user service, no sudo): a reminder no computer has told in a minute goes to your phone"
              % NAME)
        print("  - put every computer's waiting reminders and the rules marked for the Hub there, with their phones' "
              "push keys (on its disk they aren't encrypted)")
        ha = old.get("ha") if isinstance(old.get("ha"), dict) else None
        if moves and ha:
            print("  - Home Assistant's rules stop until you set it up there: nightdrive hub setup %s rules ha on" % target)
        if not phones.companion_push():
            print("  Note: no phone gets notifications from this computer yet: turn on Notifications in Companion's app.")
        if not remote.confirm("Go ahead?"):
            print("Nothing changed on %s." % ssh.target)
            return 0
        if not copy_code(ssh):
            return 1
        try:
            ask.put(ssh, UNIT, unit("%s/%s" % (facts["home"], BASE), facts["python"], cfg["url"], cfg["server"],
                                     service))
        except RuntimeError as e:
            print(e, file=sys.stderr)
            return 1
        if not (systemctl(ssh, "systemctl --user daemon-reload && systemctl --user enable %s" % NAME, "enable")
                and restart(ssh)):
            return 1
        # Home Assistant's service stays named where this is the same machine's: it has a unit and a token of its own
        write_service(dict(stamp(target, machine, cfg["server"], service), **({"ha": ha} if ha and not moves else {})))
        remind_hub.refresh()
        if sync and not sync_now():
            print("The service runs, but this computer's reminders didn't go to the Hub yet: nightdrive hub sync")
            return 1
        print("\nYour reminders come to your phone from %s while the computer is off, and it runs the rules you mark "
              "for it. nightdrive hub setup %s rules off removes it." % (machine, target))
        if moves:
            print("What is left on %s does nothing: nightdrive hub setup USER@HOST rules off there removes it." %
                  place(old))
        return 0
    finally:
        ssh.close()


def off(target, ssh=None, sync=True):
    if sync:
        sync_now(quiet=True)            # whose service it is may have changed on another computer
    if remind_hub.on() and remind_hub.service().get("ha") and same_place(remind_hub.service(), target):
        print("Home Assistant's part first, which takes its token away too: nightdrive hub setup %s rules ha off" % target,
              file=sys.stderr)
        return 1
    ssh = ssh or (ask.Local() if target == "here" else remote.Ssh(target))
    try:
        code, out, err = ssh.run(remote.sh(
            'cat "$HOME/%s" 2>/dev/null; systemctl --user disable --now %s 2>/dev/null; rm -f "$HOME/%s"; '
            'systemctl --user daemon-reload; rm -rf "$HOME/%s"' % (UNIT, NAME, UNIT, BASE)))
        if code:
            # Still there, and still telling: what it tells from stays on the Hub too, so nothing is half done
            print("Couldn't remove %s from %s: %s" % (NAME, ssh.target, remote.clean(err.strip())), file=sys.stderr)
            return 1
    finally:
        ssh.close()
    s, had = remind_hub.service(), re.search(r"--service ([0-9a-f]+)", out)
    if remind_hub.on() and not same_place(s, target) and not (had and had.group(1) == s.get("service")):
        print("%s %s. The reminders' service is on %s and stays on: nightdrive hub setup USER@HOST rules off there." %
              ("Removed what was left on" if had else "There was no service on", ssh.target, place(s)))
        return 0 if had else 1
    for name in ("service.json", "push", "waiting", "sent", "answers", "rules", "ran", "came"):
        path = os.path.join(remind_hub.folder(), name)
        shutil.rmtree(path) if os.path.isdir(path) else os.path.exists(path) and os.unlink(path)
    if sync and not sync_now():
        print("Removed there; its files go from the Hub with the next sync.")
        return 1
    print("Removed. Your reminders come on your computers only, and the rules marked for the Hub don't run "
          "(nightdrive rules list).")
    return 0


# An update: newer code than the service's

def older(code, files=None):
    return code_time(files) > (code if isinstance(code, int) else 0)


def pending():
    """service.json when the service's code is older than this checkout's, else None."""
    s = remind_hub.service()
    return s if remind_hub.on() and older(s.get("code")) else None


def ha_pending():
    """The same of Home Assistant's service, which has its own."""
    import rules_ha_setup
    s = remind_hub.service()
    ha = s.get("ha")
    return s if remind_hub.on() and isinstance(ha, dict) and older(ha.get("code"), rules_ha_setup.FILES) else None


def reach(s, what="rules update"):
    """(where, None) when it can be updated from here, or (None, the command that does it: what, on that machine)."""
    known = setup_of(s)
    where, by = known.get("where"), known.get("from")
    if where == "here" and by != phones.host():
        return None, "on %s: nightdrive hub setup here %s" % (remote.clean(by or "the Hub's machine"), what)
    if not isinstance(where, str) or not where or (where != "here" and remote.bad_target(where)):
        return None, "nightdrive hub setup USER@HOST %s (the Hub's machine)" % what
    return where, None


def update(where, ssh=None, batch=False):
    s = remind_hub.service()
    if not remind_hub.on():
        print("The reminders' service isn't on: nightdrive hub setup %s rules on" % where, file=sys.stderr)
        return 1
    known, hand = reach(s)
    if known != where:
        print("It was set up elsewhere: " + (hand or "nightdrive hub setup %s rules update" % known), file=sys.stderr)
        return 1
    if not pending():
        print("The service's code is this computer's or newer already: nothing to do.", file=sys.stderr)
        return 0
    if ssh is None:
        ssh = ask.Local() if where == "here" else remote.Ssh(where)
        if batch and where != "here":
            # A password or host key to answer fails at once (a missed step) instead of waiting
            ssh.opts += ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
    try:
        code, out, err = ssh.run(remote.sh('test -f "$HOME/%s" && echo unit || echo none' % UNIT))
        if "unit" not in out:
            print("Couldn't reach %s: %s" % (ssh.target, remote.clean(err.strip())) if code or not out else
                  "No %s on %s: nightdrive hub setup %s rules on" % (NAME, ssh.target, where), file=sys.stderr)
            return 1
        if not copy_code(ssh) or not restart(ssh):
            return 1
    except remote.SshError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        ssh.close()
    write_service(dict(s, code=code_time(), rules=RULES, updated=int(time.time())))
    remind_hub.refresh()            # the rules marked while the service didn't know them
    print("The reminders' service on %s has this computer's code now." % ssh.target, file=sys.stderr)
    return 0


def run():
    if update_service():
        return 1
    try:
        s = ha_pending()
    except Exception as e:          # the service itself is up to date by now: only a check that failed
        return failed("check Home Assistant's part", e)
    if s is None:
        return 0
    # Its code is root's there: a password to answer, so the person runs it
    where, hand = reach(s, "rules ha update")
    if where and where != "here" and not remote.known(where):
        print("    " + remote.unknown(where), file=sys.stderr)
    print(hand or "nightdrive hub setup %s rules ha update" % where)
    return 1


def update_service():
    s = pending()
    if s is None:
        return 0
    where, hand = reach(s)
    if where:
        # Named by a synced file: ssh goes there by itself only where the user has gone from here
        known = where == "here" or remote.known(where)
        if known and update(where, batch=True) == 0:
            return 0
        if not known:
            print("    " + remote.unknown(where), file=sys.stderr)
        hand = "nightdrive hub setup %s rules update" % where
    print(hand)
    return 1


def failed(what, e):
    """One line on stderr of what couldn't be done; 0, the exit code of a check that failed."""
    print("    The Hub's reminders and rules: couldn't %s (%s: %s)" % (what, type(e).__name__, remote.clean(e)),
          file=sys.stderr)
    return 0


def step(what):
    """nightdrive update's step: pending or run, → the exit code. What goes wrong in it is one line, never a traceback:
    a check that fails leaves the step out (0), a run that fails is a missed step with its command."""
    try:
        if what == "run":
            return run()
        return 1 if pending() or ha_pending() else 0
    except Exception as e:
        failed("update them" if what == "run" else "check for newer code", e)
    if what != "run":
        return 0
    try:
        where, hand = reach(remind_hub.service())
        print(hand or "nightdrive hub setup %s rules update" % where)
    except Exception:
        pass                    # update.sh has the command without the address
    return 1


def main(where, state, ha=False, again=False):
    if where != "here" and not remote.is_target(where):
        print("The reminders' service goes on the Hub's machine: nightdrive hub setup USER@HOST rules on (or here)",
              file=sys.stderr)
        return 2
    if where != "here" and (why := remote.bad_target(where)):
        print(why, file=sys.stderr)
        return 2
    if ha:
        import rules_ha_setup
        return rules_ha_setup.main(where, state, again)
    return {"on": on, "off": off, "update": update}[state](where)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) == 2 else ""
    if what in ("pending", "run"):
        sys.exit(step(what))
    print("rules_setup.py pending|run", file=sys.stderr)
    sys.exit(2)
