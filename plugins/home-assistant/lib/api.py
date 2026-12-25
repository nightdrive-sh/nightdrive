"""One request to Home Assistant's REST API: this computer's (client.py) and the Hub's rules' (config/hub/rules/ha.py,
#5735), which has its own token and address and nothing else of client.py's.
"""
import json
import urllib.request

TIMEOUT = 8              # s for a request to the chosen address


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib takes the Authorization header along to a redirect's address, an http one too: none is followed"""

    def redirect_request(self, *args):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def request(base, tok, method, path, body=None, timeout=None, host=None):
    """base's path. No token (tok None) for asking whether it answers; host: the Host header of a pinned address"""
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if tok:
        headers["Authorization"] = "Bearer " + tok
    if host:
        headers["Host"] = host
    req = urllib.request.Request(base.rstrip("/") + path, data=data, method=method, headers=headers)
    with OPENER.open(req, timeout=timeout or TIMEOUT) as r:
        raw = r.read().decode()
    return json.loads(raw) if raw.strip().startswith(("{", "[")) else raw
