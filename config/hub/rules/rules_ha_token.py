"""The token pasted to `hub setup … rules ha on` (rules_ha_setup.py, #5735), looked at on this computer: whether it is
whole before anything is sent, and why Home Assistant refused it to the Hub. Its 401 says no more than that, and the
usual cause isn't the token: a user kept to the local network is refused over Tailscale, whose addresses Home Assistant
doesn't count as local. The same token asked from here over the home network tells the two apart.

It goes only where this computer's own token may (the plugin's network.py): plain http on a home network the user named.
"""
import base64
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

# Last on the path: the plugin has a client.py of its own, and the Hub's is another
sys.path.append(str(Path(__file__).resolve().parents[3] / "plugins/home-assistant/lib"))
import api  # noqa: E402
import network  # noqa: E402

LOCAL_ONLY = ("The token is good, but its user may only log in from the local network, and to Home Assistant the Hub isn't "
              "there. Turn \"Can only log in from the local network\" off (Settings › People › Users), then paste the same "
              "token again.")
UNKNOWN = ("Home Assistant doesn't know that token (401), not from this computer either. It was deleted, its user is off, or "
           "it is another Home Assistant's: make a new one as the Hub's user.")
EITHER = ("Home Assistant doesn't take that token (401). Either its user has \"Can only log in from the local network\" on, "
          "which refuses the Hub over Tailscale too: turn it off (Settings › People › Users), the same token then works. "
          "Or Home Assistant doesn't know the token: make a new one as the Hub's user.")


def part(text):
    try:
        got = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))
    except (ValueError, RecursionError):
        return {}
    return got if isinstance(got, dict) else {}


def whole(tok):
    """Whether it is a whole long-lived token: a JWT, whose signature (HS256: 32 bytes, 43 characters) comes last, so one
    cut short at a line's end shows."""
    parts = tok.split(".")
    return len(parts) == 3 and part(parts[0]).get("alg") == "HS256" and "iss" in part(parts[1]) and len(parts[2]) == 43


def refused(tok, urls):
    """Why Home Assistant answered 401 to the Hub, as far as this computer can tell."""
    net = network.current()
    for url in urls:
        to = network.route(url, net)
        if to is None or to[1] or urllib.parse.urlsplit(url).scheme != "http":
            continue            # not over the home network: refused the same way whichever it is
        try:
            api.request(to[0], tok, "GET", "/api/")
            return LOCAL_ONLY
        except urllib.error.HTTPError as e:
            e.close()
            if e.code == 401:
                return UNKNOWN
        except (OSError, ValueError):
            pass
    return EITHER
