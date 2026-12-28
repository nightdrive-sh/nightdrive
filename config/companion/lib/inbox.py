"""Nightdrive Inbox in Companion (#3187): the messages the computer's Inbox keeps (config/inbox, docs/inbox.md), read
and changed through its own command's --json, so the window, Claude's tools and Companion agree on one store and its
rules. Nothing here writes the store itself.

The state carries only the unread count and a stamp that changes with any message (state()): the page fetches the
list and a message whole when its view is open (protocol.md › Inbox). The stamp costs a few stats a look, and the
command runs only when it changes, not every POLL.

The JSON is message.json's own fields (its sender's `from`, the `host` it was left on, its buttons), not the window's
lines made from them: Nightdrive's iOS app answers the same requests from its own copy synced through the Hub (#4075),
and the page makes the lines (web/inboxdata.js) either way. A button is pressed on the computer alone (press).
"""
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import zlib
from urllib.parse import quote

CLI = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "inbox", "cli.py")
TIMEOUT = 15        # seconds a command may take: a list reads a few dozen small JSON files
LAND_TIMEOUT = 165  # a press that lands: past the command's own wait for it (task_buttons.py: 150), or a slow landing
                    # was said to have failed while it went on
LIMIT = 100         # messages a list gives: the newest; the window has the rest
ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")    # store.py's: nothing else reaches the command
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "web")


class InboxError(ValueError):
    """The command said no (an id that isn't there): the page shows the reason."""


def message_id(mid):
    if not isinstance(mid, str) or not ID.fullmatch(mid):
        raise InboxError("No such message")
    return mid


def root():
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    return os.path.join(data, "nightdrive", "inbox")


def run(*args, timeout=TIMEOUT):
    """The inbox command with --json; its answer, or InboxError with what it printed."""
    p = subprocess.run([sys.executable, CLI, *args, "--json"], capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise InboxError((p.stderr.strip() or "Inbox didn't answer").removeprefix("inbox: "))
    return json.loads(p.stdout or "null")


# The window's own (query.decorate, store.load): the page makes its lines from `from` and `host`, as the app's copy has
# only message.json to answer with
NOT_SENT = ("folder", "sender", "elsewhere", "archived")


def public(msg):
    """A message for the page: message.json's fields, its files as this server's addresses, not the computer's paths."""
    out = {k: v for k, v in msg.items() if k not in NOT_SENT}
    files = msg.get("attachments")
    # a list row has the count of its files, a message shown whole the files themselves
    out["attachments"] = [{"name": f["name"], "type": f.get("type") or "", "size": f.get("size") or 0,
                           "url": f"/api/inbox/{msg['id']}/files/{quote(f['name'])}"}
                          for f in files if isinstance(f, dict) and f.get("name")] \
        if isinstance(files, list) else int(files or 0)
    if isinstance(msg.get("actions"), list):     # show's: each button whole (a run's `line`, a land's `state` too)
        out["actions"] = [a for a in msg["actions"] if isinstance(a, dict)]
    return out


def scoped(stamp, archived, query):
    """The version of what a list shows: the stamp, and which list it is, so a since= from another never answers same"""
    if not archived and not query:
        return stamp
    return f"{stamp}-{zlib.crc32(f'{int(bool(archived))}|{query}'.encode()):08x}"


def demo_match(m, query):
    """The window's search (config/inbox/query.py matches_search) over a demo message: every word somewhere"""
    s = m.get("from") or {}
    hay = " ".join([m.get("title") or "", m.get("body") or "", s.get("name") or "", s.get("app") or "",
                    s.get("project") or "", f"#{m['task']}" if m.get("task") else ""]).lower()
    return all(w in hay for w in query.lower().split())


class Inbox:
    def __init__(self):
        self.sig = None
        self.counts = {"unread": 0, "total": 0}

    def stamp(self):
        """Every message's message.json, its name, time and size: a read, an archive or a new one changes it."""
        parts = []
        try:
            with os.scandir(root()) as it:
                for e in it:
                    try:
                        st = os.stat(os.path.join(e.path, "message.json"))
                    except OSError:
                        continue
                    parts.append(f"{e.name}:{st.st_mtime_ns}:{st.st_size}")
        except OSError:
            pass
        return format(zlib.crc32("|".join(sorted(parts)).encode()), "08x")

    def state(self):
        sig = self.stamp()
        if sig != self.sig:
            try:
                got = run("count")
                self.counts = {"unread": int(got.get("unread") or 0), "total": int(got.get("total") or 0)}
                self.sig = sig
            except (InboxError, OSError, subprocess.SubprocessError, ValueError, AttributeError):
                pass    # the last count stays; the next look tries again
        return {**self.counts, "stamp": self.sig or ""}

    def list(self, since=None, archived=False, query=""):
        """The newest LIMIT in the inbox, or in the archive, with every word of query in each (the window's search:
        title, text, sender, task); {version, same} while since is still the version (the page looks often). The answer
        says which it is (archived, query), so the page knows an answerer that doesn't know them (an older iOS app's
        copy) from an empty archive. unread is always the inbox's, for the sidebar's counts."""
        query = " ".join(str(query or "").split())
        version = scoped(self.stamp(), archived, query)
        if since and since == version:
            return {"version": version, "same": True}
        got = run("list", "--limit", str(LIMIT), *(["--archived"] if archived else []),
                  *(["--search", query] if query else []))
        return {"version": version, "messages": [public(m) for m in got.get("messages") or []],
                "total": got.get("total", 0), "unread": got.get("unread", 0), "archived": bool(archived),
                "query": query, "source": "computer", "sync": None}

    def show(self, mid, mark_read=False):
        args = ["show", message_id(mid)] + (["--mark-read"] if mark_read else [])
        return public(run(*args))

    def file(self, mid, name):
        """A file of the message: (path, type), only one it lists, read from its own folder."""
        msg = run("show", message_id(mid))
        for f in msg.get("attachments") or []:
            if f.get("name") == name and f.get("path"):
                path = os.path.realpath(f["path"])
                folder = os.path.realpath(msg.get("folder") or "")
                if folder and path.startswith(folder + os.sep) and os.path.isfile(path):
                    return path, f.get("type") or mimetypes.guess_type(name)[0] or "application/octet-stream"
        raise InboxError("No such file")

    def read(self, mid, unread=False):
        run("read", message_id(mid), *(["--unread"] if unread else []))

    def archive(self, mid, undo=False):
        run("archive", message_id(mid), *(["--undo"] if undo else []))

    def press(self, mid, which, yes=False, target="", seen=None):
        """A button pressed, as the window's (press.py): N, or the sender's session or task. What it did, for the page.
        seen: the button as the page showed it (show's), so the command refuses one put in its place since (#4815)"""
        which = str(which)
        if not (re.fullmatch(r"[0-9]{1,4}", which) or which in PRESSABLE):
            raise InboxError("No such button")
        return run("press", message_id(mid), which, *(["--yes"] if yes else []),
                   *(["--target", str(target)] if target else []), *seen_args(seen),
                   timeout=LAND_TIMEOUT if yes else TIMEOUT)


def seen_args(seen):
    """--seen for the command: the button as a JSON object, or nothing when the page sent none"""
    if seen is None:
        return []
    if not isinstance(seen, dict):
        raise InboxError("seen is the button as show gave it")
    return ["--seen", json.dumps(seen)]


# The sender's own session, which the window offers without a button. Its task and the one made from it open in the
# page's own Tasks view; Make a task opens Tasks' New task on the computer's screen, of no use from here
PRESSABLE = ("session",)

HERE = socket.gethostname().split(".")[0]     # the demo's messages left on this computer, as store.host() names it
SID = "6f1d2c3b-0a9e-4c2d-8b1a-3e5f7a9c0d12"
DEMO = [
    {"id": "20261120-101500-a3f1", "title": "Companion: the Inbox view, have a look", "at": "2026-11-20T10:15:00+02:00",
     "task": 3187, "body": "The Inbox is in Companion now:\n\n- the messages, **newest first**\n- read and archive\n\n"
     "| Size | Layout |\n| --- | --- |\n| iPhone | the list, a message over it |\n| iPad | both side by side |",
     "from": {"kind": "claude", "session": SID, "name": "#3187 Companion inbox", "dir": "/home/demo/dotfiles",
              "project": "dotfiles", "account": "default"},
     "actions": [{"kind": "url", "label": "The docs", "url": "https://nightdrive.sh"},
                 {"kind": "run", "label": "Run the tests", "argv": ["python3", "-m", "unittest", "-q"],
                  "dir": "/home/demo/dotfiles"},
                 {"kind": "task", "label": "#3187", "task": 3187}],
     "files": [("icon.png", "image/png"), ("logo.svg", "image/svg+xml")]},     # two: the viewer's swipe (#4993)
    {"id": "20261120-091000-0c2d", "title": "Deck: the night's backup finished", "at": "2026-11-20T09:10:00+02:00",
     "body": "4 812 songs, 0 errors.", "from": {"kind": "app", "app": "Deck"}, "files": []},
    {"id": "20261119-213000-7e88", "title": "Cold Start: new menus to try", "at": "2026-11-19T21:30:00+02:00",
     "read": "2026-11-19T22:00:00+02:00", "task": 2741, "body": "Start the game and open the pause menu.",
     "host": "laptop",
     "from": {"kind": "claude", "session": SID, "name": "#2741 menus", "dir": "/home/demo/cold-start",
              "project": "cold-start", "account": "default"},
     "actions": [{"kind": "run", "label": "Start the game", "argv": ["godot", "--path", "."],
                  "dir": "/home/demo/cold-start"}],
     "files": [("logo.svg", "image/svg+xml")]},
]


class Demo(Inbox):
    """Made-up messages kept in memory (companion demo): read and archive work on them, nothing on the disk changes,
    and a button press only says what it would have done."""

    def __init__(self):
        super().__init__()
        self.msgs = [{"read": None, "task": None, "archived_at": None, "host": HERE, "actions": [], "updated": m["at"],
                      **m, "attachments": [{"name": n, "type": t, "size": 0} for n, t in m["files"]]} for m in DEMO]

    def _find(self, mid):
        m = next((m for m in self.msgs if m["id"] == message_id(mid)), None)
        if not m:
            raise InboxError("No such message")
        return m

    def stamp(self):
        return format(zlib.crc32("|".join(f"{m['id']}{m['read']}{m['archived_at']}" for m in self.msgs).encode()),
                      "08x")

    def state(self):
        live = [m for m in self.msgs if not m["archived_at"]]
        return {"unread": sum(1 for m in live if not m["read"]), "total": len(live), "stamp": self.stamp()}

    def list(self, since=None, archived=False, query=""):
        query = " ".join(str(query or "").split())
        version = scoped(self.stamp(), archived, query)
        if since and since == version:
            return {"version": version, "same": True}
        shown = [{k: v for k, v in m.items() if k not in ("body", "files")} for m in self.msgs
                 if bool(m["archived_at"]) == bool(archived) and demo_match(m, query)]
        return {"version": version, "total": len(shown),
                "unread": sum(1 for m in self.msgs if not m["read"] and not m["archived_at"]),
                "messages": [public({**m, "attachments": len(m["attachments"]), "actions": len(m["actions"])})
                             for m in shown], "archived": bool(archived), "query": query,
                "source": "computer", "sync": None}

    def show(self, mid, mark_read=False):
        m = self._find(mid)
        if mark_read and not m["read"]:
            m["read"] = "2026-11-20T12:00:00+02:00"
        return public({k: v for k, v in m.items() if k != "files"})

    def file(self, mid, name):
        if not any(f["name"] == name for f in self._find(mid)["attachments"]):
            raise InboxError("No such file")
        return os.path.join(WEB, name), mimetypes.guess_type(name)[0] or "application/octet-stream"

    def read(self, mid, unread=False):
        self._find(mid)["read"] = None if unread else "2026-11-20T12:00:00+02:00"

    def archive(self, mid, undo=False):
        self._find(mid)["archived_at"] = None if undo else "2026-11-20T12:00:00+02:00"

    def press(self, mid, which, yes=False, target="", seen=None):
        m = self._find(mid)
        which = str(which)
        if which == "session":
            return {"id": mid, "kind": "session", "label": "Session", "session": SID}
        if not which.isdigit() or int(which) >= len(m["actions"]):
            raise InboxError(f"no button {which}")
        a = m["actions"][int(which)]
        seen_args(seen)
        if seen is not None and {k: v for k, v in seen.items() if k not in ("line", "state")} != a:
            raise InboxError(f"the {seen.get('label') or 'pressed'} button has changed since you saw it: nothing was done")
        if a["kind"] == "run" and not yes:
            raise InboxError("a run button runs only with --yes, once its command and folder have been seen")
        if m["host"] != HERE and a["kind"] in ("open", "run", "session", "try", "land"):
            raise InboxError(f"left on {m['host']}: its {a['label']} button works there")
        return {"id": mid, "kind": a["kind"], "label": a["label"], "ran": a.get("argv"), "dir": a.get("dir")}
