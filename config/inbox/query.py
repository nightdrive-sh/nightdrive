"""Which messages a list shows (#3178): a search, and each row's sender lines. The window (plugins/inbox) reads these
from `list --json` rather than working them out itself, so the command, Claude and the window agree."""
import re

import store
from sender import HOME, label


def short_label(sender):
    """The list row's line: the session's name, or what it was in; an app's name."""
    kind = sender.get("kind")
    if kind == "claude":
        name = sender.get("name") or "Claude " + str(sender.get("session") or "")[:8]
        return name if sender.get("name") else f"{name} · {sender.get('project') or '?'}"
    if kind == "app":
        return sender.get("app") or "An app"
    return "A command in " + str(sender.get("dir") or "?").replace(str(HOME), "~", 1)


def elsewhere(msg):
    """The computer it was left on when that isn't this one (the Hub brings every computer's messages, #3513), else
    "": its buttons that act on that computer's files, sessions and worktrees work only there (press.LOCAL)."""
    host = msg.get("host") or ""
    return host if host and host != store.host() else ""


def decorate(summary):
    """A list row with its sender's lines, for the window; one left on another computer says which."""
    sender = summary.get("from") or {}
    away = elsewhere(summary)
    on = f" · {away}" if away else ""
    return {**summary, "elsewhere": away,
            "sender": {"label": label(sender) + on, "short": short_label(sender) + on, "kind": sender.get("kind")}}


def words(text):
    return [w for w in re.split(r"\s+", (text or "").lower()) if w]


def matches_search(msg, wanted):
    """Every word somewhere in its title, text, sender or task number, case aside."""
    if not wanted:
        return True
    hay = " ".join([msg.get("title") or "", msg.get("body") or "", label(msg.get("from") or {}),
                    f"#{msg['task']}" if msg.get("task") else ""]).lower()
    return all(w in hay for w in wanted)

