"""When the user's phone comes to the home network or leaves it, as a computer that stays there sees it (#6003): the rules
only. place_near_net.py asks the network, place_near_watch.py keeps the state and tells of it.

A phone sleeps its Wi-Fi, loses a packet, is turned off for the night: silence isn't leaving. So:
- At home it is asked every HOME_EVERY at its last address, which costs it next to nothing (measured over a night: it
  answered every time, asleep too, but for a lost packet now and then).
- Silent for QUIET, Tailscale is asked where it is. Only an answer from elsewhere, SURE times in a row, is leaving:
  the first answers may come through a relay from a phone at home too. No answer at all changes nothing.
- Away, its last address is asked every round (nothing goes to the phone, which isn't there), and Tailscale every
  AWAY_ASK, as the router may have given it another address.
- What is found first is no crossing, and it takes SURE answers from elsewhere too: a phone at home taken for one
  away would come home a minute later. After the computer's own sleep or its time elsewhere the silence counts from
  then (resume): the phone's silence before that wasn't heard.

A round changes n, a dict: here (True, False, None: not known yet), seen (last heard at home), since (watched without a
break from then), missed (its first silence after seen), asked (Tailscale, last), elsewhere (answers in a row).
"""

ROUND = 60               # s between rounds
HOME_EVERY = 2 * 60      # s between asks while it answers at home
QUIET = 5 * 60           # s of silence before Tailscale is asked
SURE = 2                 # answers from elsewhere in a row, a round apart
ASK = 2 * 60             # s between asks of a silent phone, and after LONG of silence LATER
LONG = 30 * 60
LATER = 10 * 60
AWAY_ASK = 10 * 60
SLACK = 5                # s a round may come early


def fresh(now, here=None):
    return {"here": here, "seen": now, "since": now, "missed": None, "asked": 0, "elsewhere": 0}


def resume(n, now):
    """The computer slept, or was on another network."""
    n.update(since=now, missed=None, asked=0, elsewhere=0)


def _found(n, now):
    n.update(here=True, seen=now, missed=None, elsewhere=0)


def step(n, now, ping, ask):
    """One round. ping() → whether it answers at its last address. ask() → "here", "elsewhere" or None (no answer), from
    Tailscale. → ("arrive" | "leave", when it happened) or None."""
    if n["here"]:
        return _at_home(n, now, ping, ask)
    known = n["here"] is not None
    if not ping():
        if not n["elsewhere"] and now - n["asked"] < (AWAY_ASK if known else ASK) - SLACK:
            return None
        n["asked"] = now
        where = ask()
        if where != "here":
            if not known:
                n["elsewhere"] = n["elsewhere"] + 1 if where else 0
                if n["elsewhere"] >= SURE:
                    n.update(here=False, elsewhere=0)
            return None
    _found(n, now)
    return ("arrive", now) if known else None


def _at_home(n, now, ping, ask):
    if n["missed"] is None and 0 <= now - n["seen"] < HOME_EVERY - SLACK:
        return None
    if ping():
        _found(n, now)
        return None
    # It went between seen and this: the later end, so that "when I leave home", asked for a minute before, still counts
    n["missed"] = n["missed"] or now
    silent = now - max(n["seen"], n["since"])
    if silent < QUIET:
        return None
    if not n["elsewhere"] and now - n["asked"] < (ASK if silent < LONG else LATER) - SLACK:
        return None
    n["asked"] = now
    where = ask()
    if where == "here":
        _found(n, now)
    elif where is None:
        n["elsewhere"] = 0
    else:
        n["elsewhere"] += 1
        if n["elsewhere"] >= SURE:
            n.update(here=False, elsewhere=0)
            return "leave", n["missed"]
    return None
