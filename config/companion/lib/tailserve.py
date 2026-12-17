"""Companion's entry in tailscale serve: https://<machine>.<tailnet>.ts.net:HTTPS_PORT → http://127.0.0.1:access.PORT.

Until 12.2026 the entry proxied to a Unix socket (access.SOCKET). tailscaled checks the whole serve config it is sent,
and one with a Unix socket in it may be changed only by root, so that entry kept Tailscale's operator (no sudo) from
changing anything in serve, Ferry's own entry included (#4443). The old entry is replaced here once: by the server as it
starts (migrate) and by `companion on`, both without root when nothing else in serve needs it.
"""
import json
import subprocess

import access

HTTPS_PORT = 8443           # on the tailnet; 443 is left to Ferry, which serves there
TARGET = f"http://{access.HOST}:{access.PORT}"
OLD_TARGET = f"unix:{access.SOCKET}"


def _tailscale(*args):
    """(exit code, Tailscale's own words in one line) of `tailscale serve ARGS`."""
    try:
        r = subprocess.run(["tailscale", "serve", *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)
    return r.returncode, " ".join((r.stderr.strip() or r.stdout.strip()).split())[:300]


def target():
    """What :HTTPS_PORT's / proxies to now ("" when nothing does), or None when Tailscale didn't say."""
    try:
        r = subprocess.run(["tailscale", "serve", "status", "--json"], capture_output=True, text=True, timeout=5)
        web = (json.loads(r.stdout or "{}") or {}).get("Web") or {}
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return None
    for hostport, conf in web.items():
        if hostport.endswith(f":{HTTPS_PORT}"):
            return (((conf or {}).get("Handlers") or {}).get("/") or {}).get("Proxy") or ""
    return ""


def explain(why):
    """Tailscale's refusal in the words of what to do about it."""
    if "must be root" in why:
        # Another entry in serve is a path or a Unix socket (an older Nightdrive's Companion, a Hub on this machine):
        # with it there, only root may change serve at all. Removing Companion's own takes root then too.
        return ("Tailscale lets only root change serve while it has a Unix socket or a path in it. "
                f"Run once: sudo tailscale serve --https={HTTPS_PORT} off, then nightdrive companion on")
    if "operator" in why.lower() or "access denied" in why.lower():
        return "Tailscale didn't allow it. Run once: sudo tailscale set --operator=$USER"
    return f"tailscale serve didn't start: {why}"


def on():
    """Companion's entry set (an old one replaced first); None, or what went wrong in the user's words."""
    now = target()
    if now == TARGET:
        return None         # kept through restarts; Tailscale refuses setting the same again
    if now == OLD_TARGET:
        # Replaced, not overwritten: Tailscale refuses another target on a port already served. Only our own old
        # entry: anything else on the port is someone else's, and setting ours then fails with Tailscale's words.
        code, why = _tailscale(f"--https={HTTPS_PORT}", "off")
        if code != 0:
            return explain(why)
    code, why = _tailscale("--bg", f"--https={HTTPS_PORT}", TARGET)
    return None if code == 0 else explain(why)


def off():
    _tailscale(f"--https={HTTPS_PORT}", "off")


def migrate():
    """The old Unix-socket entry moved to the port, when serve still has it. True when it is still there afterwards
    (Tailscale wants root for it): the server then answers on the old socket too, so the phone keeps working."""
    if target() != OLD_TARGET:
        return False
    why = on()
    if why:
        print(f"companion: serve still points to {access.SOCKET}: {why}", flush=True)
        return True
    print(f"companion: tailscale serve moved from {access.SOCKET} to {TARGET}", flush=True)
    return False
