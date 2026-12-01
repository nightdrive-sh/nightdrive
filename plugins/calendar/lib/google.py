#!/usr/bin/env python3
"""A Google account's calendars, read and written over CalDAV with OAuth (#4068): the sign-in and its token.

    google.py login NAME        sign in in the browser; the token goes into the login keyring
    google.py tokens NAME…      before a sync: each account's token from the keyring into its file under
                                $XDG_RUNTIME_DIR, where vdirsyncer reads it and refreshes the short-lived part
    google.py save NAME…        after a sync: a token vdirsyncer refreshed back into the keyring
    google.py logout NAME       the token out of the keyring and the runtime folder

vdirsyncer's google_calendar storage keeps its token in a file (token_file), and starts a sign-in in the browser by
itself when that file is missing. Both are wrong for us: a refresh token is as good as a password, so it lives in the
login keyring as the iCloud app password does, and the sync timer must never open a browser. So the sign-in is ours
(an installed app's loopback flow with PKCE, Google's "OAuth 2.0 for native apps"), the token is copied for each sync
into a file on the runtime tmpfs (0600, gone at logout), and sources.py leaves an account without a token out of
vdirsyncer's config (`calendar google NAME` signs in).

The OAuth client (client-id, client-secret-cmd in the account's section of calendars.conf) is the user's own: a
Desktop app client of an Internal Google Cloud project in their Workspace needs no verification by Google (README.md
› Your calendars). An installed app's client secret isn't a secret to Google, but it stays out of files all the same.
"""

import base64
import hashlib
import http.server
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import sources

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/calendar"
KEYRING_SERVICE = "nightdrive-calendar"    # the token's entry: service … google NAME (bin/calendar's, as the ICS ones)
LOGIN_TIMEOUT = 300                        # seconds the browser has for the sign-in
HTTP_TIMEOUT = 30
DONE_PAGE = (b"<!doctype html><meta charset=utf-8><title>Calendar</title><body style='font:16px sans-serif;"
             b"margin:4em'><h1>%s</h1><p>%s</p>")

# What Google's error codes at the redirect mean for the user: a Workspace admin's block is the usual one
ERRORS = {
    "access_denied": "the sign-in was cancelled, or your account may not use this app",
    "admin_policy_enforced": "your Workspace admin blocks this app: admin.google.com › Security › Access and data "
                             "control › API controls (README.md › Your calendars)",
    "org_internal": "the client is Internal to another Workspace: sign in with an account of that organisation",
}


def token_file(name):
    """The account's token file for vdirsyncer: on the runtime tmpfs, never in the home folder"""
    return sources.google_token(name)


def keyring_get(name):
    """The account's token as a dict from the login keyring, or None"""
    try:
        out = subprocess.run(["secret-tool", "lookup", "service", KEYRING_SERVICE, "google", name],
                             capture_output=True, text=True, timeout=HTTP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    try:
        token = json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None
    except ValueError:
        return None
    return token if isinstance(token, dict) and token.get("refresh_token") else None


def keyring_put(name, token):
    done = subprocess.run(["secret-tool", "store", f"--label=Calendar: Google {name}", "service", KEYRING_SERVICE,
                           "google", name], input=json.dumps(token), text=True, capture_output=True)
    if done.returncode != 0:
        sys.exit(f"calendar: the token didn't go into the keyring: {done.stderr.strip()}")


def write_private(path, text):
    """A file only this user reads, in a folder only they enter, written whole (vdirsyncer may read it any time)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    tmp.replace(path)


def read_file(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def tokens(names):
    """Each account's token into its runtime file, unless the file holds the same sign-in already (it may hold a
    fresher access token than the keyring's). An account without one in the keyring is reported, and left out of
    vdirsyncer's config by sources.py."""
    status = 0
    for name in names:
        token = keyring_get(name)
        if not token:
            print(f"calendar: Google account {name} isn't signed in: calendar google {name}", file=sys.stderr)
            status = 1
            continue
        have = read_file(token_file(name))
        if not have or have.get("refresh_token") != token["refresh_token"]:
            write_private(token_file(name), json.dumps(token))
    return status


def save(names):
    """A token vdirsyncer refreshed back into the keyring: the access token too, so the next sync doesn't refresh
    again before it is needed (an hour), and a new refresh token should Google ever send one"""
    for name in names:
        have, kept = read_file(token_file(name)), keyring_get(name)
        if have and have.get("refresh_token") and have != kept:
            keyring_put(name, have)


def logout(name):
    subprocess.run(["secret-tool", "clear", "service", KEYRING_SERVICE, "google", name], capture_output=True)
    token_file(name).unlink(missing_ok=True)


def account(name):
    """The [google NAME] section's sign-in values: address, client_id, client_secret"""
    s = next((s for s in sources.sources() if s["name"] == name and s.get("google")), None)
    if not s:
        sys.exit(f"calendar: no [google {name}] in {sources.CALENDARS}")
    secret = subprocess.run(["sh", "-c", s["client_secret_cmd"]], capture_output=True, text=True)
    if secret.returncode != 0 or not secret.stdout.strip():
        sys.exit(f"calendar: [google {name}]'s client-secret-cmd gave nothing")
    return s["user"], s["client_id"], secret.stdout.strip()


def pkce():
    """(verifier, challenge): the code only this process can exchange, should another app catch the redirect"""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def auth_url(client_id, redirect, challenge, state, address):
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        # offline: a refresh token, for the sync without a browser; consent: one even on a second sign-in
        "access_type": "offline", "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256",
        "state": state, "login_hint": address})


class Redirect(http.server.BaseHTTPRequestHandler):
    """The one request the browser brings back: its query goes to the server's `answer`"""

    def do_GET(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "code" not in query and "error" not in query:   # the browser's favicon and such
            self.send_response(404)
            self.end_headers()
            return
        self.server.answer = {k: v[0] for k, v in query.items()}
        ok = "code" in query
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(DONE_PAGE % ((b"Signed in", b"Calendar has your calendars now: you can close this tab.")
                                      if ok else (b"Not signed in", b"Calendar says why, in the terminal or its window.")))

    def log_message(self, *args):
        pass


def google_error(e):
    """An HTTPError's reason in one line (the window shows the last line): Google's error_description, else its body"""
    body = e.read().decode(errors="replace")
    try:
        data = json.loads(body)
        return data.get("error_description") or data.get("error") or body[:300]
    except (ValueError, AttributeError):
        return " ".join(body.split())[:300]


def exchange(client_id, secret, code, redirect, verifier):
    body = urllib.parse.urlencode({"code": code, "client_id": client_id, "client_secret": secret,
                                   "redirect_uri": redirect, "grant_type": "authorization_code",
                                   "code_verifier": verifier}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=HTTP_TIMEOUT) as r:
            token = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"calendar: Google didn't give a token: {google_error(e)}")
    except OSError as e:
        sys.exit(f"calendar: Google didn't answer: {e}")
    if not token.get("refresh_token"):
        sys.exit("calendar: Google gave no refresh token: try again (the sign-in asks for offline access)")
    # vdirsyncer's OAuth session refreshes the access token when expires_at has passed
    token["expires_at"] = time.time() + float(token.get("expires_in", 0))
    return token


def login(name):
    address, client_id, secret = account(name)
    server = http.server.HTTPServer(("127.0.0.1", 0), Redirect)   # loopback, a free port: Google's native-app flow
    server.answer = None
    server.timeout = 1
    redirect = f"http://127.0.0.1:{server.server_port}"
    verifier, challenge = pkce()
    state = secrets.token_urlsafe(24)
    url = auth_url(client_id, redirect, challenge, state, address)
    print(f"Sign in as {address} in the browser. If it doesn't open, open this address:\n{url}", flush=True)
    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + LOGIN_TIMEOUT
    while server.answer is None and time.monotonic() < end:
        server.handle_request()    # returns after server.timeout without a request, so the deadline holds
    server.server_close()
    answer = server.answer
    if not answer:
        sys.exit("calendar: no sign-in in five minutes: try again")
    if answer.get("state") != state:
        sys.exit("calendar: the sign-in's answer wasn't for this one: try again")
    if "error" in answer:
        sys.exit(f"calendar: {ERRORS.get(answer['error'], answer['error'])}")
    keyring_put(name, exchange(client_id, secret, answer["code"], redirect, verifier))
    token_file(name).unlink(missing_ok=True)   # the next sync copies the new one
    print(f"Signed in: the token is in the login keyring (service {KEYRING_SERVICE} google {name}).")


def main(argv):
    what, names = (argv[0], argv[1:]) if argv else ("", [])
    if what == "login" and len(names) == 1:
        login(names[0])
    elif what == "tokens":
        sys.exit(tokens(names))
    elif what == "save":
        save(names)
    elif what == "logout" and len(names) == 1:
        logout(names[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
