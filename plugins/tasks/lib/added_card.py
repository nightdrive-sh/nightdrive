"""The tasks a run or a project manager added, as cards in its thread (#4481): added.py writes each to SID.added.jsonl
in place of a notification, and here they go among the conversation's lines where they happened, as another
session's message does (Thread.qml draws the card: AddedCard, through SessionMessage's place).

A card goes before the first line said after the task was added (yours, Claude's words, a session's message), so the
tool calls that added them stay one run of steps ("15 steps · Bash") with the card under it. Those that land before
the same line are one card: "15 tasks added". The lines come with their entry's time (transcript.py's stamps), which
is taken off here: what the window gets is as before, with the cards.

A card's line: {role: "assistant", kind: "added", text: its words, from: {kind: "added", tasks: [{id, number, title,
undo, at}]}}; at, when it was added, tells the card whether the window has read its tasks since (#5913). Its own kind,
so nothing that looks for your lines or Claude's last words takes it for one.

An app's own conversation (chat.py) gets the same for what the app added in it (#5469: a print in Forge, through
`tasks chat added`), each by the app's own ref: {..., from: {kind: "items", items: [{ref, title}]}}, the kit's
ClaudeItemCard in its ClaudeThread. A kind apart from the tasks' card, whose Undo and Do task such a thing hasn't; those
that land before the same line as tasks are a card of their own after the tasks' one.
"""

from datetime import datetime

import added


def stamp(text):
    """A transcript's time (2026-12-07T07:12:34.567Z) as seconds, None when there is none"""
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp() if text else None
    except ValueError:
        return None


def words(items):
    """The card's words, which `tasks thread` prints too: "Task added: #5 Title", "15 tasks added: #4466–#4480" """
    if len(items) == 1:
        one = items[0]
        return "Task added: " + (f"#{one['number']} " if one.get("number") else "") + one.get("title", "")
    return f"{len(items)} tasks added: {added.numbers(items)}"


def words_of_things(items):
    """ "Added: Fidget clicker", "Added 3: Lid, Base, Lock" """
    titles = [i.get("title") or "" for i in items]
    return ("Added: " if len(items) == 1 else f"Added {len(items)}: ") + ", ".join(titles)


def things(items):
    kept = [{"ref": i["ref"], "title": i.get("title") or ""} for i in items]
    return {"role": "assistant", "kind": "added", "text": words_of_things(items), "from": {"kind": "items", "items": kept}}


def cards(items):
    """The tasks' card and the app's things' card of those at one place, each only when it has any"""
    tasks = [i for i in items if not i.get("ref")]
    own = [i for i in items if i.get("ref")]
    return ([card(tasks)] if tasks else []) + ([things(own)] if own else [])


def card(items):
    tasks = [{k: i.get(k) for k in ("id", "number", "title", "undo", "at")} for i in items]
    return {"role": "assistant", "kind": "added", "text": words(items), "from": {"kind": "added", "tasks": tasks}}


def merge(lines, items):
    """lines (stamped, oldest first) with the cards of items (added.read) among them, the stamps taken off"""
    stamps = [stamp(l.get("ts")) for l in lines]
    # The project manager's pane reads only the conversation's tail (transcript.asking): what came before its first
    # line isn't in it, nor gathered at its top
    first = next((s for s in stamps if s is not None), None)
    at = {}                       # a line's place → the tasks whose card goes before it (len(lines): at the end)
    for it in items:
        if first is not None and it["at"] < first:
            continue
        place = next((n for n, l in enumerate(lines)
                      if l.get("kind") != "tool" and stamps[n] is not None and stamps[n] > it["at"]), len(lines))
        at.setdefault(place, []).append(it)
    out = []
    for n, line in enumerate(lines + [None]):
        if n in at:
            out += cards(at[n])
        if line is not None:
            out.append({k: v for k, v in line.items() if k != "ts"})
    return out


def lines(sid, said):
    """said, a session's stamped lines, with the cards of what it added; unstamped as before when it added nothing"""
    items = added.read(sid) if sid else []
    if not items:
        return [{k: v for k, v in l.items() if k != "ts"} for l in said]
    return merge(said, items)
