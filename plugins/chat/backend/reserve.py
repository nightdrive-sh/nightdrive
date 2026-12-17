"""A nickname reserved without commands (#5158): one network's NickServ, spoken to on the user's behalf.

How each network does it is its networks.json entry's "reserve" (#5148's results, § 4):
- code: REGISTER, then the code the network mails is typed in Chat (Libera, Rizon; the test network's Ergo).
- link: REGISTER, then a link in the mail (DALnet).
- browser: REGISTER, then one step on the network's web page (OFTC: a CAPTCHA behind the link in NickServ's reply,
  good for an hour; "reverify" asks for a new one, and says when it was done already), opened from Chat.
- none: the network has no way to reserve a name (IRCnet, EFnet; QuakeNet, whose Q keeps an account, not the nickname,
  #5221): said plainly, once, in the entry's own "why" when it has one.
- unknown: Chat doesn't know the network's way yet: said too.

The password is made here and never typed: soju notices NickServ's REGISTER and keeps it as the network's SASL login
(tried, soju 0.11), so the next connection is logged in by itself; a copy stays in names.json (0600, beside soju's
own data) for when the user asks to see it. A network without SASL (OFTC, #5210) has "identify": soju is told to
send it on each connection instead (a connect-command), as its saved SASL login is never used there. NickServ's words never reach the window as messages: they are read here
(the replies to REGISTER carry the password on Libera), and the state they lead to is told as a "reserve" event.

A reply Chat doesn't know is neither: its password is kept and its words shown as a note, not an error, as it may
have worked (OFTC's success read as a refusal lost its password, #5210).

States (state.json's "names", one per network): offer, code, link, browser, done (said once, then seen), none and
unknown (said once, then seen), later (the user said Not now), code-later (Not now while the code was awaited: asked
again the next time Chat opens), asking (a reply awaited: not kept over a restart). A code awaited when Chat opens is
first checked with NickServ's INFO: the mail's link (Libera's has one) confirms it without Chat, and then it is done.
"""

import json
import os
import re
import secrets
import string
import subprocess
import threading
import time

SERVICES = {"nickserv", "bouncerserv"}      # spoken to by Chat itself, never shown as conversations
SETTLE = 1.5            # seconds after NickServ's last line before its reply is read as a whole (it comes in several)
ANSWER_WAIT = 20        # seconds NickServ may take to answer at all
SHOWN = {"offer", "asking", "code", "link", "browser", "done", "none", "unknown"}   # what the window shows a card for
# NickServ's words, as Ergo, Atheme (Libera) and Anope (Rizon, DALnet) put them. Success is looked for first: a
# success can mention what would go wrong ("if you do not verify within a day")
# OFTC (oftc-ircservices' NS_REG_COMPLETE): "Nickname aurora has been registered successfully and is now yours to use"
REGISTERED = re.compile(r"created|registered to|now registered|nickname \S+ registered|registered successfully"
                        r"|now yours|has been sent|sent to|passcode|verification code|activation", re.I)
VERIFIED = re.compile(r"logged in|verified|confirmed|activated|account created|now identified", re.I)
# Nothing registered: the name is someone's, the address or password wasn't taken, or it must wait
REFUSED = re.compile(r"already (registered|exists)|is reserved|not available|not a valid|invalid"
                     r"|must (wait|be connected)|too (short|soon|weak)", re.I)
TAKEN = re.compile(r"already (registered|exists)", re.I)
# IDENTIFY's answers: OFTC "You are successfully identified as", Atheme "You are now identified for", Ergo "You're now
# logged in as"; failures "Identify failed", "Invalid password", "Authentication failed"
OWN = re.compile(r"identified (as|for)|logged in as|now recognized", re.I)
NOT_OWN = re.compile(r"failed|invalid|incorrect|not identified", re.I)
# OFTC's REVERIFY (#5210): "You're already verified." once its web page was done, else a new link
VERIFIED_PAGE = re.compile(r"already verified", re.I)
LINK_LIFE = 55 * 60     # seconds a web page's link is taken to work (OFTC's: an hour); a new one asked after
# A code typed for an account confirmed already (by the mail's link, #5175): Atheme "is not awaiting", Ergo "already
# logged into an account"
CONFIRMED = re.compile(r"not awaiting|already (verified|confirmed|activated|logged in)", re.I)
# NickServ's INFO on the account (#5175): asked when Chat opens while it waits for the code, as the mail's link may have
# confirmed it meanwhile. An account shown, and not said to wait, is confirmed: Atheme (Libera) "Registered : …" and
# "has not completed registration verification" while it waits, Anope (Rizon) "Time registered", Ergo "Registered at"
# (Ergo shows no unconfirmed account at all: "not registered")
INFO_SHOWN = re.compile(r"registered\s*(at)?\s*:|time registered|information on", re.I)
NOT_REGISTERED = re.compile(r"is not registered|isn't registered|no such (account|nick)", re.I)
LAPSE = 3 * 86400       # seconds after REGISTER past which an unconfirmed name is taken as dropped by the network
UNCONFIRMED = re.compile(r"not (yet )?(completed|been)?\s*\w*\s*(verif|confirm|activat)|unverified|unconfirmed"
                         r"|pending verification|awaiting", re.I)
URL = re.compile(r"https?://\S+")
KEYRING_SERVICE = "nightdrive-chat"     # the login keyring's item: service, network, account (secret-tool's attributes)
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def password():
    """Letters and digits only: some services read a leading - or : as something else."""
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(24))


def said(lines):
    """NickServ's reply as one calm sentence or two, without its commands (/msg …) or the password it repeats."""
    out = []
    for ln in lines:
        for s in re.split(r"(?<=[.!])\s+", ln):
            if s and "/" not in s and "password" not in s.lower():
                out.append(s.strip())
    # Whole: the card wraps it (a cut one ended mid-word, #5210)
    return " ".join(out)


class Names:
    def __init__(self, net):
        self.net, self.d = net, net.d
        self.conf = net.info.get("reserve") or {"how": "unknown"}
        self.pending = None         # {"stage": register | verify, "lines": [...], "last": t, "until": t}

    # -- kept
    @property
    def state(self):
        return self.d.state.setdefault("names", {}).get(self.net.key, {})

    def _set(self, **st):
        with self.d.lock:
            self.d.state.setdefault("names", {})[self.net.key] = st
            self.d._save()
        self.tell()

    def _secrets(self):
        path = os.path.join(self.d.home, "names.json")
        try:
            with open(path) as f:
                return path, json.load(f)
        except (OSError, ValueError):
            return path, {}

    def _keep(self, account, pw):
        """pw None takes this network's password out."""
        with self.d.lock:
            path, kept = self._secrets()
            if pw is None:
                kept.pop(self.net.key, None)
            else:
                kept[self.net.key] = {"account": account, "password": pw}
            fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(kept, f)
            os.replace(path + ".tmp", path)

    def _forget(self):
        """A REGISTER refused: its password worked nowhere. soju saved it as the login when it was sent, so soju's
        is taken back too, or every connection would try it (and Libera from a VPN would refuse it)."""
        self._keep("", None)
        self.net.sess.send("PRIVMSG BouncerServ :sasl reset")

    # -- told
    def tell(self):
        st = self.state
        name = self.net.info.get("name", self.net.key)
        self.net.emit("reserve", state=st.get("state", "") if st.get("state") in SHOWN else "",
                      how=self.conf.get("how", "unknown"), nick=st.get("account") or self.net.sess.nick,
                      email=st.get("email", ""), url=st.get("url", ""), error=st.get("error", ""), note=st.get("note", ""),
                      why=self.why(name), reserved=st.get("state") in ("done", "seen") and self.net.key in self._secrets()[1],
                      keyring=st.get("keyring", ""), own_why=self.conf.get("why", "") if self.conf.get("how") == "none" else "")

    def why(self, name):
        how = self.conf.get("how")
        if how == "none":
            # QuakeNet (#5221) has accounts but no nicknames kept: its own line says so, rather than "can't"
            return self.conf.get("why") or f"Names can't be reserved on {name}: someone else may use yours while you're away."
        if how == "unknown":
            return f"Chat can't reserve a name on {name} yet."
        out = f"So no one else can use it on {name} while you're away."
        if self.conf.get("hides"):
            out += f" {name} then hides this computer's address from others, too."
        if self.conf.get("needed"):
            out += f" From a VPN or a cloud computer, {name} lets in only reserved names."
        return out

    # -- when it matters
    def first(self):
        """The network's first connection: the reservation offered (or its absence said), once."""
        if self.state.get("state"):
            return
        how = self.conf.get("how", "unknown")
        self._set(state=how if how in ("none", "unknown") else "offer")

    def burst(self):
        """Connected again: what still waits for the user is shown again; a reply awaited when Chat closed isn't
        coming any more."""
        st = self.state
        # A success read as a refusal before #5210 (OFTC's words, kept as the error): taken up as the success it was
        # once its password is in names.json again (set anew with NickServ while still identified)
        said_ = st.get("error", "")
        if (st.get("state") == "offer" and REGISTERED.search(said_) and not REFUSED.search(said_)
                and (self._secrets()[1].get(self.net.key) or {}).get("account") == st.get("account")):
            self._registered(st, said_)
            st = self.state
        if st.get("state") == "asking" and st.get("stage") == "check":     # closed while it checked: checked again
            st = {**st, "state": "code"}
        if st.get("state") == "asking" and st.get("stage") == "reverify":     # closed while it asked: asked again
            self._set(**{**st, "state": "browser"})
            st = self.state
        if st.get("state") == "asking":
            # A REGISTER unanswered may still have registered: unclear, so a refusal of the next try is checked
            self._set(**{**st, "state": "offer" if st.get("stage") == "register" else "code",
                         "error": "No answer came: try again.", "unclear": st.get("stage") == "register" or st.get("unclear", False)})
        elif st.get("state") in ("code", "code-later") and st.get("account"):
            # Waiting for the code: the mail's link may have confirmed it while Chat was closed (#5175). NickServ is
            # asked first, and the code asked again only if it still waits (Not now on it: asked again too)
            # The card says Asking meanwhile: a code typed then would be dropped (#5182's review)
            self.net.sess.send(f"PRIVMSG NickServ :INFO {st['account']}")
            self._ask("check")
            self._set(**{**st, "state": "asking", "stage": "check"})
        elif st.get("state") == "browser" and self.conf.get("reverify"):
            self.check_page(quiet=True)     # done while Chat was closed, or its link expired meanwhile
        elif st.get("state") in SHOWN:
            self.tell()
        # Reserved, but its password never reached the keyring (locked and left unanswered, Chat closed meanwhile):
        # tried again each time Chat opens, until it is there (#5182's review)
        if st.get("state") in ("done", "seen", "browser") and st.get("keyring") != "saved":
            threading.Thread(target=self._to_keyring, daemon=True).start()

    def account(self, name):
        """The network says who one is logged in as (WHOIS 330, 900): reserved, whichever way it was done."""
        st = self.state
        # Not on the web page's step (OFTC): logged in there before its page is done, which the card still asks for
        if name and st.get("state") in ("offer", "later", "link", "none", "unknown", ""):
            self._set(state="seen", account=name)
        self.net.emit("account", account=name)

    # -- the user's answers (on the network's thread)
    def reserve(self, email):
        email = email.strip()
        if self.pending or self.state.get("state") not in ("offer", "later", ""):
            return          # a second press, or one asked already: one REGISTER at a time
        if not EMAIL.match(email):
            raise ValueError("That doesn't look like an email address.")
        if self.conf.get("how") not in ("code", "link", "browser"):
            raise ValueError(self.why(self.net.info.get("name", self.net.key)))
        # A try that got no answer may still have registered: the same password again, so the two can't differ
        account = self.net.sess.nick
        kept = self._secrets()[1].get(self.net.key) or {}
        pw = kept.get("password") if kept.get("account") == account else None
        pw = pw or password()
        self._keep(account, pw)
        self.net.sess.send(f"PRIVMSG NickServ :REGISTER {pw} {email}")
        self._ask("register")
        self._set(state="asking", stage="register", account=account, email=email, since=time.time(),
                  unclear=bool(pw == kept.get("password") and self.state.get("unclear")))

    def code(self, code):
        code = code.strip()
        st = self.state
        if self.pending or st.get("state") != "code":
            return
        if not code or " " in code:
            raise ValueError("The code is one word, as the mail has it.")
        line = self.conf.get("verify", "VERIFY REGISTER {account} {code}").format(account=st.get("account", ""), code=code)
        self.net.sess.send("PRIVMSG NickServ :" + line)
        self._ask("verify")
        self._set(**{**st, "state": "asking", "stage": "verify", "error": ""})

    def dismiss(self):
        st = self.state
        # Not now on the offer: not asked again. On the code: asked again the next time Chat opens, as the mail may
        # still be on its way and the registration lapses without it. On what was only said: seen
        now = st.get("state")
        if now == "browser":
            # Done on the web page's step: asked whether it was (OFTC's REVERIFY), then the done card with the
            # password, as on a network that mails a code (#5210). A network that can't tell: taken as done
            if self.conf.get("reverify"):
                self.check_page()
            else:
                self._done(st)
            return
        later = "later" if now == "offer" else "code-later" if now in ("code", "asking") else "seen"
        self._set(**{**st, "state": later, "error": ""})
        self.pending = None

    def show_password(self, where=""):
        """where "card": for the done card, which shows it with Copy (Jari, 15.12.2026); else asked in ⋯ (a toast)."""
        _, kept = self._secrets()
        k = kept.get(self.net.key)
        if not k:
            raise ValueError("Chat didn't reserve a name here, so it has no password for it.")
        self.net.emit("password", account=k["account"], password=k["password"], card=where == "card")

    def check_page(self, quiet=False):
        """The web page's step (OFTC): REVERIFY says "already verified" once it is done, else gives a new link.
        quiet: asked by Chat itself (it opened, or the link is old), so the card stays as it is meanwhile."""
        if self.pending:
            if not quiet and self.pending["stage"] == "refresh":    # Done while Chat asked itself: the same answer
                self.pending["stage"] = "reverify"
                self._set(**{**self.state, "state": "asking", "stage": "reverify", "error": "", "note": ""})
            return
        self.net.sess.send("PRIVMSG NickServ :" + self.conf["reverify"])
        self._ask("refresh" if quiet else "reverify")
        if quiet:
            self.tell()
        else:
            self._set(**{**self.state, "state": "asking", "stage": "reverify", "error": "", "note": ""})

    def _identify(self, account, pw):
        """A network without SASL (OFTC): soju sends NickServ's IDENTIFY on each connection instead. soju's network
        update reconnects it, once, right after the REGISTER."""
        line = self.conf["identify"].format(account=account, password=pw)
        # soju's BouncerServ reads \ and " as escapes even in quotes (a nick may have a \). It replaces the network's
        # connect-commands: Chat made this network, and sets none of its own there otherwise
        cmd = ("PRIVMSG NickServ :" + line).replace("\\", "\\\\").replace('"', '\\"')
        self.net.sess.send(f'PRIVMSG BouncerServ :network update {self.net.key} -connect-command "{cmd}"')

    # -- reserved
    def _done(self, st):
        """The name is the user's: said on the card with its password, and the password put in the login keyring too, so
        it can be found without Chat (Passwords and Keys: "Chat: Libera aurora"). Chat itself never needs it there: soju
        logs in with its own copy. On a thread of its own: a locked keyring asks the user, which mustn't stop the network."""
        if st.get("keyring") == "saved":       # put there on the web page's step already (OFTC)
            self._set(**{**st, "state": "done", "error": "", "note": ""})
            return
        self._set(**{**st, "state": "done", "error": "", "note": "", "keyring": ""})
        threading.Thread(target=self._to_keyring, daemon=True).start()

    def _to_keyring(self):
        _, kept = self._secrets()
        k = kept.get(self.net.key)
        # Only on the desktop's own bus: a test's chatd (no session bus, or CHAT_NO_KEYRING) never reaches the user's
        # keyring, where a secret-tool asked the user for a password once (#4751)
        if not k or os.environ.get("CHAT_NO_KEYRING") or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
            return
        name = self.net.info.get("name", self.net.key)
        try:
            done = subprocess.run(["secret-tool", "store", f"--label=Chat: {name} {k['account']}", "service",
                                   KEYRING_SERVICE, "network", self.net.key, "account", k["account"]],
                                  input=k["password"], text=True, capture_output=True, timeout=120)
            saved = done.returncode == 0
        except (OSError, subprocess.SubprocessError):
            saved = False
        with self.d.lock:
            st = self.state
            if st.get("state") in ("done", "seen", "browser"):
                self._set(**{**st, "keyring": "saved" if saved else "no"})

    # -- NickServ's replies
    def _ask(self, stage):
        now = time.monotonic()
        self.pending = {"stage": stage, "lines": [], "last": now, "until": now + ANSWER_WAIT}

    def heard(self, text):
        if self.pending:
            self.pending["lines"].append(text)
            self.pending["last"] = time.monotonic()

    def _registered(self, st, text):
        how = self.conf.get("how")
        st = {**st, "state": how, "error": "", "note": "", "unclear": False}
        k = self._secrets()[1].get(self.net.key) or {}
        if self.conf.get("identify") and k.get("password"):
            self._identify(k["account"], k["password"])
        if how == "browser":
            url = URL.search(text)
            st.update(url=(url[0] if url else self.conf.get("url", "")).rstrip(".,)"), linked=time.time())
            self._set(**{**st, "keyring": ""})
            # The name is the user's already (the page only confirms it): its password in the keyring now
            threading.Thread(target=self._to_keyring, daemon=True).start()
        else:
            self._set(**st)

    def tick(self):
        """Called between reads: NickServ's reply read once it has all come, or its silence once it is too long."""
        p = self.pending
        now = time.monotonic()
        st = self.state
        if (not p and st.get("state") == "browser" and self.conf.get("reverify")
                and time.time() - st.get("linked", 0) > LINK_LIFE):
            self.check_page(quiet=True)     # the link expires (OFTC: in an hour): a new one, or done meanwhile
            return
        if not p or (p["lines"] and now - p["last"] < SETTLE) or (not p["lines"] and now < p["until"]):
            return
        self.pending = None
        st, text = self.state, " ".join(p["lines"])
        name = self.net.info.get("name", self.net.key)
        if p["stage"] == "check":
            confirmed = INFO_SHOWN.search(text) and not UNCONFIRMED.search(text)
            # Never confirmed, and long gone: the network dropped it (Libera after a day or so), so no code can work
            # any more. Only by age: Ergo says "not registered" of an account waiting for its code, too
            lapsed = NOT_REGISTERED.search(text) and time.time() - st.get("since", time.time()) > LAPSE
            if lapsed:
                self._forget()
                self._set(**{**st, "state": "offer", "stage": "", "error": f"The reservation on {name} lapsed, "
                             "as its mail wasn't confirmed in time: reserve it again."})
            else:
                self._done(st) if confirmed else self._set(**{**st, "state": "code", "stage": "verify", "error": ""})
        elif p["stage"] in ("reverify", "refresh"):
            url = URL.search(text)
            if VERIFIED_PAGE.search(text) or (p["stage"] == "reverify" and p["lines"] and st.get("nudged")):
                # Done, or Done again after it said not yet: the done card all the same, so the card (and Chat's
                # asking every hour) can end (review of #5210)
                self._done(st)
            else:
                # Not done yet (or no answer): the card again, with the new link when one came. Asked by Chat
                # itself, it says nothing; it asks again after LINK_LIFE, not at the next tick
                note, error = st.get("note", ""), ""
                if p["stage"] == "reverify" and p["lines"]:
                    note = f"{name} doesn't see it done yet: open the page again, or press Done again to leave it."
                elif p["stage"] == "reverify":
                    note, error = "", f"{name} didn't answer: press Done again in a moment."
                self._set(**{**st, "state": "browser", "url": url[0].rstrip(".,)") if url else st.get("url", ""),
                             "linked": time.time(), "note": note, "error": error,
                             "nudged": st.get("nudged") or bool(p["stage"] == "reverify" and p["lines"])})
        elif not p["lines"]:
            self._set(**{**st, "state": "offer" if p["stage"] in ("register", "own") else "code",
                         "error": f"{name} didn't answer: try again in a moment.",
                         "unclear": p["stage"] in ("register", "own") or st.get("unclear", False)})
        elif p["stage"] == "own":
            # The name refused after an unclear try: one's own if its kept password logs in
            if OWN.search(text) and not NOT_OWN.search(text):
                self._registered(st, text)
            else:
                self._forget()
                self._set(**{**st, "state": "offer", "unclear": False, "note": "",
                             "error": f"{st.get('account', '')} is someone else's on {name}."})
        elif p["stage"] == "register":
            if REGISTERED.search(text) and not REFUSED.search(text):
                self._registered(st, text)
            elif TAKEN.search(text) and st.get("unclear"):
                # Taken, after a try whose answer never came or wasn't understood: maybe by that try. Its password,
                # the same one, tells: IDENTIFY with it (review of #5210)
                k = self._secrets()[1].get(self.net.key) or {}
                line = self.conf.get("identify", "IDENTIFY {account} {password}")
                self.net.sess.send("PRIVMSG NickServ :" + line.format(account=k.get("account", ""), password=k.get("password", "")))
                self._ask("own")
                self._set(**{**st, "state": "asking", "stage": "own", "error": "", "note": ""})
            elif REFUSED.search(text) and not st.get("unclear"):
                self._forget()
                self._set(**{**st, "state": "offer", "error": said(p["lines"]) or f"{name} didn't take it."})
            else:
                # Words Chat doesn't know (or a refusal after such words, which may have been a success): the
                # password stays, so a try again sends the same one, and the words are shown as they are
                self._set(**{**st, "state": "offer", "unclear": True, "error": "",
                             "note": said(p["lines"]) or f"{name} answered in words Chat doesn't know."})
        elif VERIFIED.search(text) or CONFIRMED.search(text):
            self._done(st)
        else:
            self._set(**{**st, "state": "code", "error": said(p["lines"]) or "That code didn't work."})
