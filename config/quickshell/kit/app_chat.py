"""An app's own `chat` command, whole: one conversation for the app, over the same machinery (claude_chat.py), with what
the window shows kept as the user writes, what a message has read, and the proposals that wait. Calendar's, Files' and
Mail's chats are this with their rules, tools and what they keep of the window; Deck's too, which keeps nothing (#5775).

    <app> chat can                     {can, why, and what Access says: read, modify …}
    <app> chat ACTION [OPTION…] [-- TEXT…]   tasks chat ACTION: show, say, stop, permit, new; say's own options: `own`
    <app> chat paste|unpaste …         a picture pasted (⌘V) or dropped into the field (claude_chat.paste_command)
    <app> chat turn                    which of the user's messages is being answered: one yes to reading covers one
                                       (mcp.json's asks_once)
    and the app's tools, their arguments as JSON on stdin (`answer`, given to run)

An app's lib adds this folder to the END of its sys.path, as for claude_chat.py.
"""

import fcntl
import json
import os
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import claude_chat

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../mcp"))     # access (rights), and the tools' own


class ChatError(Exception):
    """A line for the user, or for Claude"""


def given():
    """A tool's arguments, on stdin"""
    try:
        args = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        raise ChatError("The arguments must be JSON.") from None
    if not isinstance(args, dict):
        raise ChatError("The arguments must be a JSON object.")
    return args


def words(e):
    """A command's failure in its own words: notmuch says what is wrong with a query"""
    said = getattr(e, "stderr", None)
    return (said.strip() if isinstance(said, str) else "") or str(e)


class AppChat:
    """name: the app's, in its window and in Claude's list. key: the conversation's and its state folder's. area: its
    Access area ("" for none asked here) and access, that area's name in Settings; rights: which of it `can` tells. own:
    say's options, which shown(own) turns into what is kept of the window. ascii: what a tool answers is escaped (Files:
    a name that isn't UTF-8 goes through)."""

    def __init__(self, name, key, system, tools, area="", access="", rights=("read", "modify", "delete"), own=(),
                 shown=None, ascii=False):
        self.name, self.key, self.system, self.tools = name, key, system, tools
        self.area, self.access, self.asked, self.own, self.shown, self.ascii = area, access, rights, own, shown, ascii

    # --- what it keeps: the user's own, for them alone -----------------------------------------------------------------

    def state_dir(self):
        """Made on the way, with folder() inside it"""
        path = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nightdrive" / self.key / "claude"
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        return path

    def folder(self):
        """Where it works: an empty folder to Claude Code, which finds a conversation by its folder"""
        path = self.state_dir() / "chat"
        path.mkdir(exist_ok=True, mode=0o700)
        return path

    @contextmanager
    def alone(self):
        """One at a time: the tools and the window write the same files"""
        with open(self.state_dir() / "lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def load(self, name):
        path = self.state_dir() / f"{name}.json"
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            raise ChatError(f"{path} can't be read. New conversation (⋯) starts afresh.") from None
        return kept if isinstance(kept, dict) else {}

    def store(self, name, data):
        path = self.state_dir() / f"{name}.json"
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f)     # escaped: a file name that isn't UTF-8 comes back as it was
        os.replace(tmp, path)

    def showing(self):
        """What was on show as the user last wrote: {turn, and what shown() gave}. The tools read it as they are called,
        as a line written while a turn runs goes to that turn."""
        return self.load("showing")

    def keep_showing(self, own):
        kept = {"turn": uuid.uuid4().hex, **self.shown(own)}
        with self.alone():
            self.store("showing", kept)

    def forget(self):
        """A new conversation has seen nothing and proposed nothing"""
        with self.alone():
            for name in ("showing", "seen", "offers"):
                (self.state_dir() / f"{name}.json").unlink(missing_ok=True)

    # --- the proposals -------------------------------------------------------------------------------------------------

    def offers(self):
        return self.load("offers").get("offers", [])

    def waiting(self):
        """For the window: the proposals that wait"""
        with self.alone():
            return {"offers": [o for o in self.offers() if o["state"] == "open"]}

    def put(self, offer, replaces, brief, most, here="", dropped="dropped"):
        """A proposal among those that wait (most), in the place of the one it replaces; its id. brief(offer): an
        answered one as Claude is told of it, which is all that stays on the disk. here: the tool that shows what
        accepting made. With alone()"""
        accepting = lambda o: any(i["state"] == "accepting" for i in o.get("items", []))     # noqa: E731
        offers = self.offers()
        old = next((o for o in offers if o["id"] == replaces and o["state"] == "open"), None) if replaces else None
        if replaces and not old:
            raise ChatError(f"No proposal {replaces!r} waits: the user has answered it, or it isn't there. Propose without replaces.")
        if old and accepting(old):
            raise ChatError(f"The user is accepting that proposal now: propose without replaces, after {here} shows what was made.")
        if old:
            old["state"] = "replaced"
        offer.update(id=secrets.token_hex(4), state="open", made=int(time.time()))
        offers.append(offer)
        # The oldest that wait go, but not one being accepted now: its results come back to it (settle)
        for o in [o for o in offers if o["state"] == "open" and not accepting(o)][:-most]:
            o["state"] = dropped
        self.store("offers", {"offers": [o if o["state"] == "open" else brief(o) for o in offers[-50:]]})
        return offer["id"]

    def added(self, things):
        """A card in the conversation of what accepting made (claude_chat.added): only that, it is made either way"""
        return claude_chat.added(self.key, things)

    # --- the command --------------------------------------------------------------------------------------------------

    def rights(self):
        """{read, modify …} of its Access area"""
        import access   # config/mcp's: here, as only these lines need it
        rules = access.load()
        return {r: rules.value(self.area, r) for r in self.asked}

    def can(self):
        out = claude_chat.can(self.name)
        return dict(out, **self.rights()) if out["can"] and self.area else out

    def argv(self, action, rest):
        if action not in claude_chat.ACTIONS:
            raise ChatError("chat takes can, " + ", ".join(claude_chat.ACTIONS))
        why = claude_chat.why_not(self.name)
        if why:
            raise ChatError(why)
        options, text = claude_chat.split(rest)
        own = {}
        for name in self.own:
            own[name], options = claude_chat.take(options, name)
        # Only say: an answer to its question goes on with the same message, on the same yes and what was on show then
        if action == "say":
            if self.area and self.rights()["read"] == "no":
                raise ChatError(f"Claude can't read your {self.key}: Settings › Claude › Access › {self.access} says No.")
            if self.shown:
                self.keep_showing(own)
            options = ["--dir", str(self.folder()), "--name", self.name, "--system", self.system,
                       "--only-tools", ",".join(self.tools), *options]
        return claude_chat.command(options, action, self.key, text)

    def new(self, rest):
        """A new conversation, and only once the old one has ended: its proposals go with it"""
        done = subprocess.run(self.argv("new", rest))
        if done.returncode == 0:
            self.forget()
        return done.returncode

    def main(self, args, answer=lambda action, rest: None):
        """answer(action, rest): what the app's own commands answer, as JSON; None for one that isn't its own"""
        action, rest = (args[0], args[1:]) if args else ("", [])
        if action == "turn":
            print(self.showing().get("turn", ""))
            return 0
        if action == "new":
            return self.new(rest)
        if action in claude_chat.PASTES:
            claude_chat.become(claude_chat.paste_command(self.name, action, rest, pictures_only=True))
        out = self.can() if action == "can" else answer(action, rest)
        if out is None:
            claude_chat.become(self.argv(action, rest))
        print(json.dumps(out, ensure_ascii=self.ascii))
        return 0

    def run(self, answer=lambda action, rest: None):
        try:
            sys.exit(self.main(sys.argv[1:], answer))
        except (ChatError, LookupError, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
            sys.exit(words(error))
