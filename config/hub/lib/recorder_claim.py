#!/usr/bin/env python3
"""One computer takes a phone's recording in, not every one on (#5515): before converting DEVICE/NAME.m4a, Recorder's
incoming.py claims it on the Hub by writing DEVICE/NAME.claim in `recorder-in` on base 0. The Hub takes one write on a
base, so of two computers that pulled the recording within seconds one gets the claim and the other a 409 with the
winner's claim, and leaves the m4a for the winner's deletion to remove (recorder_in_rule.put_away). Without it both
converted and transcribed it: the same ffmpeg makes the same WAV, but another version or CPU may not, and the Hub then
kept "NAME (host).wav" and Voxtype's second transcript went to the conflicts folder.

    recorder_claim.py DEVICE NAME
    exit 0: this computer's to take in (claimed, its own claim, or no Hub joined: no other computer gets it)
    exit 3: another computer's (its name on stdout)
    exit 1: the Hub couldn't be asked (why on stderr): the recording waits, as taken now it might be taken twice

A process of its own, run by incoming.py, because the Hub's modules and Recorder's share names (settings).

- A claim carries this computer's id (a random one kept in the Hub's state, `claim-id`) and its time. One older than
  STALE whose m4a is still on the Hub is a computer that stopped half way (shut down mid-convert, closed before its
  sync sent the m4a's deletion, or failing at it every time): it is taken over on its version, which only one computer
  gets too. Its own claim is never renewed, so one that keeps failing gives it up after STALE. An m4a gone from the
  Hub was taken in: a stale claim on it is left (a computer that slept through the deletion, asked before its sync).
- Claims stay on the Hub: a deleted one's tombstone would stay anyway, and without its time a computer that never came
  back couldn't be told from one still at work. A claim is some 100 bytes a recording; the computers' rule and the
  phone's accept only *.m4a, so neither pulls them.
"""
import hashlib
import json
import os
import secrets
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apps  # noqa: E402
import client as hubclient  # noqa: E402
import settings  # noqa: E402

COLLECTION = "recorder-in"
STALE = 2 * 3600        # seconds: a claim older than this is a computer that stopped; ffmpeg's own limit is 30 min
MINE, ELSEWHERE, NO_ANSWER = 0, 3, 1
TRIES = 3               # writes on a newer base: a removed or stale claim met in between


def claim_id():
    """This computer's id in its claims, made once. Not the machine id: the Hub's other devices read the claims."""
    path = settings.state_dir() / "claim-id"
    try:
        known = path.read_text().strip()
        if known:
            return known
    except OSError:
        pass
    made = secrets.token_hex(8)
    settings.write_atomic(path, made.encode())
    return made


def holder(state):
    """(id, host, time) of a 409's claim; an unreadable or lost one is no one's, at time 0."""
    try:
        d = json.loads(state.body)
        return str(d["by"]), str(d.get("host") or "another computer"), float(d["at"])
    except (ValueError, KeyError, TypeError):
        return "", "another computer", 0.0


def claim(hub, device, name, me, now=None):
    """(MINE, "") or (ELSEWHERE, host). Raises the client's Offline, ServerChanged and HubError."""
    path = "%s/%s.claim" % (device, name)
    base = 0
    for _ in range(TRIES):
        at = time.time() if now is None else now
        body = json.dumps({"by": me, "host": apps.host(), "at": int(at)}).encode()
        try:
            hub.put(COLLECTION, path, body, base, hashlib.sha256(body).hexdigest())
            return MINE, ""
        except hubclient.Conflict as e:
            st = e.state
            if st.deleted or st.damaged:
                base = st.version       # no claim there now (removed by hand, its content lost): free
                continue
            by, host, when = holder(st)
            if by == me:
                return MINE, ""         # an import tried again: as it was, its time kept
            if at - when < STALE:
                return ELSEWHERE, host
            m4a = hub.get(COLLECTION, "%s/%s.m4a" % (device, name))
            if m4a.version == 0 or m4a.deleted:
                return ELSEWHERE, host  # taken in: the sync's pull removes the m4a here
            base = st.version           # a stopped computer's: taken over
    return ELSEWHERE, "another computer"


def main(argv):
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    cfg = settings.load_config()
    if not cfg:
        return MINE
    hub = hubclient.Client(cfg["url"], cfg.get("server"))
    try:
        got, host = claim(hub, argv[0], argv[1], claim_id())
    except (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError, OSError) as e:
        print("The Hub couldn't say whether another computer takes it in: %s" % e, file=sys.stderr)
        return NO_ANSWER
    finally:
        hub.close()
    if host:
        print(host)
    return got


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
