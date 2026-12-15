"""The commands a channel's owner types (#5192): /mode, /topic, /op, /deop, /voice, /kick, /invite, /part, and /quote
for anything else, so an owner is never stuck (ChanServ told one to /MODE #chan -s after REGISTER). Pure: each becomes
the IRC lines to send, or a ValueError saying how it is typed; chatd.py sends them, network.py tells what comes back.
/me, /msg and /join stay in chatd.py, as they open or join something in the window.
"""

import ircclient

HELP = "/me, /msg, /join, /part, /topic, /mode, /op, /deop, /voice, /kick, /invite and /quote"
USAGE = {
    "mode": "/mode [#channel] +modes [arguments]",
    "topic": "/topic [#channel] [new topic]",
    "op": "/op name …", "deop": "/deop name …", "voice": "/voice name …", "devoice": "/devoice name …",
    "kick": "/kick name [reason]",
    "invite": "/invite name [#channel]",
    "part": "/part [#channel]",
    "quote": "/quote IRC line",
}
ALIASES = {"raw": "quote", "t": "topic", "leave": "part", "k": "kick"}
_SET = {"op": "+o", "deop": "-o", "voice": "+v", "devoice": "-v"}


def known(word):
    """The command's own name (/raw is /quote), or None for one this file doesn't have."""
    word = ALIASES.get(word.lower(), word.lower())
    return word if word in USAGE else None


# Names a MODE line takes at most: a server applies as many as its ISUPPORT MODES (3 to 4) and drops the rest unsaid
MODES = 3


def channel(t):
    return bool(t) and t[0] in "#&"


def named(t):
    """A channel typed as /join takes it: "foo" is #foo."""
    return t if channel(t) else "#" + t


def lines(word, rest, target):
    """IRC lines for /word rest typed in the conversation target (a channel or a person). One line only: a line
    break in rest (⇧⏎) would end the line and begin another command, so it is refused, not sent."""
    word = known(word)
    rest = rest.strip()
    if "\n" in rest or "\r" in rest or "\0" in rest:
        raise ValueError(f"/{word} is one line: {USAGE[word]}")
    args = rest.split()
    here = target if channel(target) else ""

    def chan(given=None):
        """The channel given first, else the one open; a person's conversation has none."""
        if given and channel(given):
            return given
        if not here:
            raise ValueError(f"Not in a channel: {USAGE[word]}")
        return here

    if word == "quote":
        if not rest:
            raise ValueError(USAGE[word])
        return [rest]
    if word == "mode":
        if args and channel(args[0]):
            ch, modes = args[0], args[1:]
        else:
            ch, modes = chan(), args
        ircclient.check_target(ch)
        return [f"MODE {ch}" + (" " + " ".join(modes) if modes else "")]
    if word == "topic":
        if args and channel(args[0]):
            ch, text = args[0], rest[len(args[0]):].strip()
        else:
            ch, text = chan(), rest
        ircclient.check_target(ch)
        return [f"TOPIC {ch}" + (f" :{text}" if text else "")]     # none: the topic is asked, and comes as 332
    if word in _SET:
        if not args:
            raise ValueError(USAGE[word])
        ch = chan()
        for n in args:
            ircclient.check_target(n)
        sign, letter = _SET[word]
        groups = [args[i:i + MODES] for i in range(0, len(args), MODES)]
        return [f"MODE {ch} {sign}{letter * len(g)} {' '.join(g)}" for g in groups]
    if word == "kick":
        if not args:
            raise ValueError(USAGE[word])
        ch = chan()
        nick, reason = args[0], rest[len(args[0]):].strip()
        ircclient.check_target(nick)
        return [f"KICK {ch} {nick}" + (f" :{reason}" if reason else "")]
    if word == "invite":
        if not args:
            raise ValueError(USAGE[word])
        ch = named(args[1]) if len(args) > 1 else chan()
        ircclient.check_target(args[0])
        ircclient.check_target(ch)
        return [f"INVITE {args[0]} {ch}"]
    if word == "part":
        ch = named(args[0]) if args else chan()
        ircclient.check_target(ch)
        return [f"PART {ch}"]
    raise ValueError(f"Chat doesn't know /{word}")
