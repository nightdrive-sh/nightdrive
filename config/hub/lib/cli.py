#!/usr/bin/env python3
"""`nightdrive hub`: this computer's side of Nightdrive Hub (#3391), which carries apps' files between devices.

    nightdrive hub setup [here|USER@HOST|URL]  put a Hub on this computer or another over ssh and join it, or join
                                            one (setup.py, remote.py)
    nightdrive hub setup here|USER@HOST ask on|off [--limit N] [--new-token]
                                            Ask Claude on the Hub's machine while the computer is off (../ask)
    nightdrive hub setup here|USER@HOST chat on|off|update
                                            Chat's soju on the Hub's machine, and mentions to the phone; update:
                                            its soju rebuilt for a moved pin (nightdrive update does it, #5188)
                                            (plugins/chat/hub/hubsetup.py)
    nightdrive hub join [URL] [--no-timer] [--yes]
                                            remember the Hub, sync once, and on every change from then on; without
                                            URL, one of the person's own Hubs found in the tailnet (find.py). Again
                                            after the Hub's id changed (status hub_changed): asks, then syncs with it
    nightdrive hub find [--json]            the Hubs in the tailnet
    nightdrive hub setup here|USER@HOST rules on|off|update
                                            reminders and rules while the computer is off (../rules/rules_setup.py)
    nightdrive hub setup here|USER@HOST rules ha on|off|update [--new-token]
                                            Home Assistant for those rules (../rules/rules_ha_setup.py)
    nightdrive hub sync [--quiet] [--json] [--allow-deletes] [--only APP [--wait S]]
                                            --only: that collection alone; --wait: tried again for up to S seconds
                                            while the Hub is out of reach or another sync runs (remind_hub.py's)
    nightdrive hub status [--json]
    nightdrive hub timer on|off             the sync on every change and every few minutes (systemd: the timer and
                                            nightdrive-hub-live.service)
    nightdrive hub live                     the service: a sync within seconds of a change here or on the Hub (live.py)
    nightdrive hub leave                    stop syncing; every file stays on this computer

The timer runs `sync --quiet`, as a fallback to the live service. A Hub out of reach is normal for a laptop and isn't an error: the changes wait in the
manifest, the status says so, and the next sync sends them.
"""
import argparse
import contextlib
import json
import os
import subprocess
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import client as hubclient  # noqa: E402
import manifest as mf  # noqa: E402
import offsite  # noqa: E402
import settings  # noqa: E402
import sync  # noqa: E402
import trouble  # noqa: E402

TIMER = "nightdrive-hub-sync.timer"
LIVE = "nightdrive-hub-live.service"
UNITS = (TIMER, LIVE)
TRY, RETRY = 10, 1.5     # seconds a request of `sync --only` may take, and between its tries
BESIDE = 5      # seconds a sync waits for the lock of a collection that has its own
LEAVE = 30      # seconds `hub leave` does: a sync beside it is short, but doing the phone's answers may take a while
NAMED = 5       # skipped files named in a collection's line; --json has them all
# The units' files in this repo. link.sh links them into ~/.config/systemd/user, and `systemctl disable` removes such a
# link along with the enablement, so "on" after "off" enables them by this path, which links them again (as
# bin/companion).
UNIT_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "systemd", "user")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def timer(on):
    """The live service and the timer on or off. NIGHTDRIVE_HUB_NO_TIMER leaves them alone: a test with a throwaway
    home still talks to the person's real systemd, which must not start syncing their own files."""
    if os.environ.get("NIGHTDRIVE_HUB_NO_TIMER"):
        return "left alone (NIGHTDRIVE_HUB_NO_TIMER)"
    units = [os.path.normpath(os.path.join(UNIT_DIR, u)) for u in UNITS] if on else list(UNITS)
    cmd = ["systemctl", "--user", "enable" if on else "disable", "--now"] + units
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("systemctl: " + (r.stderr.strip() or "failed"))
    return "on" if on else "off"


def unexpected(e):
    """A bug's traceback to the journal; the status has only its line."""
    if not isinstance(e, (hubclient.HubError, hubclient.ServerChanged, OSError)):
        traceback.print_exception(type(e), e, e.__traceback__)


def sync_one(hub, name, rule, server, newest, allow_deletes):
    """One collection's report. What ends its sync is in the report's error, so the other apps go on; only the Hub out of
    reach or another Hub ends them all."""
    report = sync.Report(name)
    try:
        s = sync.Sync(hub, rule, allow_deletes)
        report = s.report
        s.run(server, newest)
    except (hubclient.Offline, hubclient.ServerChanged):
        raise
    except Exception as e:
        unexpected(e)
        report.error = trouble.why(e)
        # A download it stopped half way (a bad hash) leaves the kept connection mid-answer: the next app's first
        # request on it would fail as if the Hub were out of reach (#5511, recorder-in syncing after recorder)
        hub.close()
    return report.as_json()


def sync_beside(hub, url, name, rule, server, allow_deletes):
    """sync_one of a collection with a lock of its own (Rule.own_lock). Its newest version is asked under that lock: one
    known from before is older than what a sync beside this one has seen since, which reads as a Hub put back. So is
    whether this is still the Hub: one left or changed while this waited gets nothing (Busy: tried again, on the
    config as it is then). The files of another Hub go before the first sync with this one (Rule.forget)."""
    with settings.Lock(name, BESIDE):
        cfg = settings.load_config() or {}
        if (cfg.get("url"), cfg.get("server")) != (url, server):
            raise settings.Busy("Another Hub was joined, or this one left, meanwhile")
        if mf.Manifest(name).server != server:
            rule.forget()
        return sync_one(hub, name, rule, server, hub.collections().get(name, 0), allow_deletes)


def run_sync(allow_deletes=False, only=None, timeout=hubclient.TIMEOUT):
    """Syncs every collection once and writes the status, whatever happened: an error that left the last "ok" in place
    would hide that nothing syncs (#4676). Returns the status.

    only: {collection: rule}, those alone (`nightdrive sync`'s bundles, settings_rule.py). Their reports go into the
    status beside the others', but the Hub's own state and last sync stay as the last whole sync left them: one
    collection synced isn't every app synced. Returns that sync's own status then. One with a lock of its own
    (Rule.own_lock) doesn't wait for a whole sync then, once this computer's Hub is known."""
    cfg = settings.load_config()
    if not cfg:
        raise LookupError("Not joined to a Hub: nightdrive hub join URL")
    whole = settings.read_json(settings.status_file(), {}) or {}
    status = {} if only else whole
    status.update(url=cfg["url"], last_try=now(), error=None)
    status.pop("skipped", None)
    hub = hubclient.Client(cfg["url"], timeout=timeout)
    try:
        beside = only and cfg.get("server") and all(r.own_lock for r in only.values())
        with contextlib.nullcontext() if beside else settings.Lock():
            info = hub.info()
            if cfg.get("server") and info["server"] != cfg["server"]:
                # Another Hub at this address: the old one lost or set up again, or another machine under a reused
                # name (#4348), which would get every app's data. Nothing syncs until the person joins it again
                # (`hub join URL`, Settings › Hub's Use the new Hub…), which says whose machine it is and asks.
                status.update(state="hub_changed", new_server=info["server"],
                              error="Another Hub answers at %s (its id changed): nothing syncs until you join it "
                                    "again (nightdrive hub join %s)" % (cfg["url"], cfg["url"]))
                # Every collection's, whichever were asked for
                settings.write_json(settings.status_file(), dict(whole, **status) if only else status)
                return status
            if not cfg.get("server"):
                # Joined just now (or joined again after a change): every collection starts over with this Hub,
                # adding and merging only (manifest.start), and it is the Hub from now on
                settings.save_config(cfg["url"], info["server"])
                status.pop("new_server", None)
            hub.server = info["server"]
            status["offsite"] = offsite.read(info)
            newest = hub.collections()
            reports = {}
            for name, rule in (only or apps.rules()).items():
                # A collection the Hub hasn't got is at version 0: a cursor past that is a Hub restored from a backup
                if not rule.own_lock:
                    reports[name] = sync_one(hub, name, rule, info["server"], newest.get(name, 0), allow_deletes)
                    continue
                try:
                    reports[name] = sync_beside(hub, cfg["url"], name, rule, info["server"], allow_deletes)
                except settings.Busy:
                    if only:
                        raise
                    # Its own sync runs: that one's report is in the status. What came for it since is for the next
                    # sync, which the live service starts at once (skipped)
                    status.setdefault("skipped", []).append(name)
                    old = (settings.read_json(settings.status_file(), {}) or {}).get("collections", {}).get(name)
                    if old:
                        reports[name] = old
            status.update(server=info["server"], collections=reports)
            failed = ["%s: %s" % (n.capitalize(), r["error"]) for n, r in reports.items() if r["error"]]
            if failed:
                status.update(state="error", error="; ".join(failed))
            else:
                status.update(state="ok", last_ok=now())
    except hubclient.Offline as e:
        status.update(state="offline", error=str(e))
    except settings.Busy:
        raise       # the sync that holds the lock writes the status
    except Exception as e:
        unexpected(e)
        status.update(state="error", error=trouble.why(e))
    finally:
        hub.close()
    if only:
        whole = settings.read_json(settings.status_file(), {}) or {}     # as another sync may have left it meanwhile
        whole.setdefault("collections", {}).update(status.get("collections") or {})
        settings.write_json(settings.status_file(), whole)
    else:
        settings.write_json(settings.status_file(), status)
    return status


def pending():
    """{collection: {"changed": n, "deleted": n}}: what this computer has to send, read from the files now."""
    out = {}
    for name, rule in apps.rules().items():
        try:
            changed, gone = mf.Manifest(name).pending(mf.scan(rule.root(), rule.accept, name, rule.flat))
        except OSError:
            changed, gone = [], []      # the sync meets the same and says why
        out[name] = {"changed": len(changed), "deleted": len(gone)}
    return out


def summary(rep):
    if rep.get("missing"):
        return "its folder is gone, so nothing was synced (and nothing deleted on the Hub) until it is back"
    if rep.get("emptied"):
        return ("its folder has none of its %d files (a disk not mounted?), so nothing was synced and nothing deleted "
                "on the Hub: nightdrive hub sync --allow-deletes deletes them there" % rep["held_deletes"])
    parts = ["failed: %s" % rep["error"]] if rep.get("error") else []
    if rep.get("moved"):
        parts.append("its folder changed (was %s): synced afresh, nothing deleted" % rep["moved"])
    for key, word in (("fetched", "fetched"), ("sent", "sent"), ("deleted_here", "deleted here"),
                      ("deleted_there", "deleted on the Hub")):
        if rep[key]:
            parts.append("%d %s" % (rep[key], word))
    if rep.get("merged"):
        parts.append("%d edited on two devices: merged" % len(rep["merged"]))
    if rep["kept_both"]:
        parts.append("%d edited on two devices: both kept" % len(rep["kept_both"]))
    if rep["revived"]:
        parts.append("%d deleted elsewhere but edited here: kept" % len(rep["revived"]))
    if rep.get("mended"):
        parts.append("%d lost on the Hub: sent again" % len(rep["mended"]))
    if rep.get("renamed"):
        parts.append("%d renamed on one device: kept under the new name" % len(rep["renamed"]))
    if rep.get("adjusted"):
        parts.append("%d given a task number" % len(rep["adjusted"]))
    if rep.get("respelled"):
        parts.append("%d renamed from macOS's spelling to the Hub's" % len(rep["respelled"]))
    if rep["skipped"]:
        named = ["%s (%s)" % x for x in sorted(rep["skipped"].items())]
        more = ["%d more" % (len(named) - NAMED)] if len(named) > NAMED else []
        parts.append("%d skipped: %s" % (len(named), ", ".join(named[:NAMED] + more)))
    if rep["held_deletes"]:
        parts.append("%d deletions held back: nightdrive hub sync --allow-deletes sends them" % rep["held_deletes"])
    return ", ".join(parts) or "up to date"


def cmd_join(a):
    import find
    url = a.url
    if not url:
        url = find.pick()
        if not url:
            return 1
    url = url.rstrip("/")
    hub = hubclient.Client(url)
    try:
        info = hub.info()
    except (hubclient.Offline, hubclient.HubError) as e:
        print("Can't join %s: %s" % (url, e), file=sys.stderr)
        return 1
    finally:
        hub.close()
    # Whose machine it is, when Tailscale knows it: a Hub gets every app's data (#4348). An address given by hand is
    # the person's choice, so another's machine is only warned of here; join without one never offers it (find.pick)
    own = find.owner_of(url)
    if own and not own["mine"] and a.url:
        print("Warning: %s is %s. Everything Tasks, Notes, Inbox, Recorder and Snippets hold here goes to it." %
              (own["host"], find.describe(own)), file=sys.stderr)
    old = settings.load_config()
    if old and old["url"] == url and old.get("server") and old["server"] != info["server"] and not a.yes:
        # The sync stopped on this (hub_changed): joining again is how the person says this Hub is the right one
        print("This isn't the Hub this computer synced with: its id changed (%s, now %s). A Hub set up again "
              "answers so, and so does another machine given its name." % (old["server"], info["server"]))
        if own:
            print("It runs on %s, %s." % (own["host"], find.describe(own)))
        try:
            answer = input("Sync with it from now on? Everything here is merged into it, nothing is deleted. [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() not in ("y", "yes"):
            print("Nothing changed; the sync stays stopped.")
            return 1
    # The id is not saved here but by the first sync, which sees there is none and starts fresh: the same path whether
    # this is the first Hub or a replacement
    same = old and old["url"] == url and old.get("server") == info["server"]
    settings.save_config(url, info["server"] if same else None)
    print("Joined the Hub at %s (%s)." % (url, info["server"]))
    code = cmd_sync(argparse.Namespace(quiet=False, json=False, allow_deletes=False, only=None, wait=0))
    if not a.no_timer:
        print("Sync on every change: " + timer(True))
    return code


def sync_only(name, wait, allow_deletes):
    """run_sync of one collection, tried again for up to `wait` seconds while the Hub is out of reach (a Wi-Fi that comes
    up after waking) or another sync runs."""
    rule = apps.rules().get(name)
    if rule is None:
        raise ValueError("No app %r syncs here (nightdrive hub status)" % name)
    end = time.monotonic() + wait
    while True:
        busy = None
        try:
            # A short timeout: a request over a network just gone hangs, and the lock with it
            st = run_sync(allow_deletes, {name: rule}, timeout=max(2, min(TRY, wait or TRY)))
        except settings.Busy as e:
            busy = e
        if (busy is None and st.get("state") != "offline") or time.monotonic() + RETRY > end:
            if busy:
                raise busy
            return dict(st, collections={name: st["collections"][name]} if st.get("collections") else {})
        time.sleep(RETRY)


def cmd_sync(a):
    try:
        st = sync_only(a.only, a.wait, a.allow_deletes) if a.only else run_sync(a.allow_deletes)
    except LookupError as e:
        if a.quiet:
            return 0        # the timer of a computer that has left: nothing to do
        print(e, file=sys.stderr)
        return 1
    except settings.Busy as e:
        if not a.quiet:
            print(e)
        return 0
    if a.json:
        print(json.dumps(st, indent=1))
    elif st["state"] == "offline":
        if not a.quiet:
            print("The Hub is out of reach; the changes wait here. (%s)" % st["error"])
    elif st["state"] in ("error", "hub_changed"):
        print("Sync failed: %s" % st["error"], file=sys.stderr)
    elif not a.quiet:
        for name, rep in st["collections"].items():
            print("%s: %s" % (name.capitalize(), summary(rep)))
    return 1 if st["state"] in ("error", "hub_changed") else 0


def cmd_status(a):
    cfg = settings.load_config()
    st = settings.read_json(settings.status_file(), {}) or {}
    out = {"joined": bool(cfg), "url": cfg and cfg["url"], "server": cfg and cfg.get("server"),
           "state": st.get("state"), "error": st.get("error"), "last_try": st.get("last_try"),
           "last_ok": st.get("last_ok"), "collections": st.get("collections", {}), "pending": pending()}
    out["offsite"] = st.get("offsite")
    out["live"] = live_running()
    out["reminders"] = reminders()
    # Each collection's line as the text below has it, for Settings › Hub (HubLevels.qml) and Claude's hub_status
    out["lines"] = {name: status_line(out["collections"].get(name), p) for name, p in out["pending"].items()}
    if a.json:
        print(json.dumps(out, indent=1))
        return 0
    if not cfg:
        print("Not joined to a Hub (nightdrive hub join).")
        return 0
    print("Hub: %s" % cfg["url"])
    print("Last sync: %s%s" % (out["last_ok"] or "never",
                               "" if out["state"] in (None, "ok") else " (then %s: %s)" % (out["state"], out["error"])))
    if out["offsite"]:
        print("The Hub's copy off its machine: %s" % offsite.line(out["offsite"]))
    if out["live"] is not None:
        print("Sync on every change: %s" % ("on" if out["live"] else "off (every few minutes; nightdrive hub timer on)"))
    for name, line in out["lines"].items():
        print("%s: %s" % (name.capitalize(), line))
    print("Reminders on your phone while this computer is off: %s" %
          ("on" if out["reminders"]["on"] else "off (nightdrive hub setup USER@HOST rules on)"))
    return 0


def reminders():
    """Whether the Hub's machine tells the phone reminders and runs rules while the computer is off (`hub setup …
    rules on`): {"on", "where": where it was set up, None when that isn't known, "home": whether it has Home Assistant}."""
    import remind_rule
    r = remind_rule.remind_hub()
    s = r.service()
    where = (s.get("setup") or {}).get("where") if isinstance(s.get("setup"), dict) else None
    return {"on": r.on(), "where": where if isinstance(where, str) else None, "home": r.on() and bool(s.get("ha"))}


def live_running():
    """Whether nightdrive-hub-live.service runs (the sync on every change), None where it isn't asked (a test)."""
    if os.environ.get("NIGHTDRIVE_HUB_NO_TIMER"):
        return None
    r = subprocess.run(["systemctl", "--user", "is-active", "--quiet", LIVE], capture_output=True)
    return r.returncode == 0


def status_line(rep, p):
    """What the last sync of a collection did, and what waits to be sent from here now."""
    wait = p["changed"] + p["deleted"]
    return (summary(rep) if rep else "not synced yet") + ("; %d change%s to send" % (wait, "s" * (wait != 1)) if wait
                                                          else "")


def cmd_timer(a):
    print("Sync on every change: " + timer(a.state == "on"))
    return 0


def cmd_live(a):
    import live
    return live.main()


def cmd_find(a):
    import find
    return find.cmd_find(a)


def cmd_setup(a):
    import remote
    if a.where and remote.is_target(a.where) and not remote.bad_target(a.where):
        remote.remember(a.where)        # what nightdrive update may open by itself later
    if a.rest and a.rest[0] == "chat":
        # `setup WHERE chat on|off`: Chat's soju on the Hub's machine (plugins/chat/hub/hubsetup.py, #5164)
        if len(a.rest) != 2 or a.rest[1] not in ("on", "off", "update") or not a.where:
            print("nightdrive hub setup USER@HOST|here chat on|off|update", file=sys.stderr)
            return 2
        # realpath: ~/.config/hub is a link into the checkout, where the plugin is
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "..",
                                        "plugins/chat/hub"))
        import hubsetup
        return hubsetup.main(a.where, a.rest[1])
    if a.rest and a.rest[0] == "rules":
        # `setup WHERE rules on|off`: reminders on the phone while the computer is off (config/hub/rules, #5733)
        # `rules ha on|off`: Home Assistant for the rules that run there (rules_ha_setup.py, #5735)
        ha = a.rest[1:2] == ["ha"]
        if len(a.rest) != 2 + ha or a.rest[-1] not in ("on", "off", "update") or not a.where:
            print("nightdrive hub setup USER@HOST|here rules [ha] on|off|update", file=sys.stderr)
            return 2
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "rules"))
        import rules_setup
        return rules_setup.main(a.where, a.rest[-1], ha, a.new_token)
    if a.rest:
        # `setup WHERE ask on|off`: Ask Claude on the Hub's machine (config/hub/ask/install.py, #4421)
        if len(a.rest) != 2 or a.rest[0] != "ask" or a.rest[1] not in ("on", "off") or not a.where:
            print("nightdrive hub setup USER@HOST|here ask on|off", file=sys.stderr)
            return 2
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ask"))
        import install
        return install.main(a.where, a.rest[1], a.limit, a.new_token)
    import setup
    return setup.main(a)


def leave_reminders(cfg):
    """The Hub forgotten, this computer's reminders and phones taken off it first, or it would go on telling them, the
    cancelled ones too (#5733). All under the reminders' lock: a sync beside this one would put them back there, or
    here for the next Hub joined."""
    import remind_rule
    rule, why = remind_rule.RemindRule(), None
    rule.leaving = True
    with settings.Lock(rule.name, LEAVE):
        if cfg and cfg.get("server") and rule.remind_hub().leave():
            hub = hubclient.Client(cfg["url"], cfg["server"], timeout=TRY)
            try:
                hub.info()
                why = sync_one(hub, rule.name, rule, cfg["server"], hub.collections().get(rule.name, 0), True)["error"]
            except (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError, OSError) as e:
                why = str(e)
            finally:
                hub.close()
        settings.forget_config()
        rule.forget()
    if why:
        print("This computer's reminders stay on the Hub (%s): your phone may still get them from there. nightdrive hub "
              "join, then leave again, takes them away." % why, file=sys.stderr)


def cmd_leave(a):
    print("Sync on every change: " + timer(False))
    try:
        leave_reminders(settings.load_config())
    except (OSError, settings.Busy) as e:
        settings.forget_config()        # whatever stays here is another Hub's no longer: its first sync forgets it
        print("This computer's reminders stay on the Hub: %s" % e, file=sys.stderr)
    # What the bar warns of is that Hub's: its copy off its machine, or another Hub at its address
    st = settings.read_json(settings.status_file(), None)
    if st:
        settings.write_json(settings.status_file(), dict(st, state=None, error=None, offsite=None))
    print("Left the Hub. Every file stays on this computer; nightdrive hub join joins again.")
    return 0


def tcp_port(text):
    """--port's value: a TCP port, 1 to 65535 (it goes into install-server.sh's, ssh's and tailscale serve's lines)."""
    try:
        n = int(text)
    except ValueError:
        n = 0
    if not 1 <= n <= 65535:
        raise argparse.ArgumentTypeError("%r isn't a port (1 to 65535)" % text)
    return n


def main(argv=None):
    p = argparse.ArgumentParser(prog="nightdrive hub", description="Nightdrive Hub: apps' files on every device.")
    sub = p.add_subparsers(dest="command", required=True)
    su = sub.add_parser("setup", help="a Hub on this computer (here) or another over ssh (USER@HOST), or join one (URL); asks when not told")
    su.add_argument("where", nargs="?", help="here, USER@HOST (ssh), or a running Hub's address")
    su.add_argument("--port", type=tcp_port, help="the Hub's HTTPS port on the tailnet (default 8470)")
    su.add_argument("--owner", help="whose Hub it is, on a tagged machine")
    su.add_argument("rest", nargs="*", metavar="ask|chat|rules on|off|update", help="Ask Claude, Chat or your "
                    "reminders on the Hub's machine while your computer is off (docs/hub.md)")
    su.add_argument("--limit", type=int, default=30, help="ask on: requests a day (default 30)")
    su.add_argument("--new-token", action="store_true", help="ask on, rules ha on: a new token even when one is set")
    su.set_defaults(fn=cmd_setup)
    j = sub.add_parser("join", help="join a Hub, sync once and on every change from then on")
    j.add_argument("url", nargs="?", help="the Hub's address, e.g. https://hub.tailnet.ts.net; without it, the Hub "
                   "found in your tailnet")
    j.add_argument("--no-timer", action="store_true", help="sync only when asked")
    j.add_argument("--yes", action="store_true", help="join without asking when the Hub at the address has changed")
    j.set_defaults(fn=cmd_join)
    f = sub.add_parser("find", help="the Hubs in your tailnet")
    f.add_argument("--json", action="store_true")
    f.set_defaults(fn=cmd_find)
    s = sub.add_parser("sync", help="sync now")
    s.add_argument("--quiet", action="store_true", help="say nothing unless it fails (the timer's)")
    s.add_argument("--json", action="store_true")
    s.add_argument("--allow-deletes", action="store_true", help="send deletions the guard held back")
    s.add_argument("--only", metavar="APP", help="that app alone (a name of hub status)")
    s.add_argument("--wait", type=float, default=0, metavar="S", help="with --only: try for up to S seconds")
    s.set_defaults(fn=cmd_sync)
    st = sub.add_parser("status", help="when the last sync was, and what waits to be sent")
    st.add_argument("--json", action="store_true")
    st.set_defaults(fn=cmd_status)
    t = sub.add_parser("timer", help="the sync on every change (and every few minutes) on or off")
    t.add_argument("state", choices=["on", "off"])
    t.set_defaults(fn=cmd_timer)
    sub.add_parser("live", help="the service that syncs on every change, here or on the Hub").set_defaults(fn=cmd_live)
    sub.add_parser("leave", help="stop syncing; the files stay").set_defaults(fn=cmd_leave)
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (RuntimeError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
