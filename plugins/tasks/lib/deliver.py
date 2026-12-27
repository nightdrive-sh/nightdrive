#!/usr/bin/env python3
"""What the user writes to a session, given to it: a task's (work.say), a project manager's (pm.say) and an app's own
conversation's (chat.say) alike."""

import runs


def changed(sid, old, text, whose):
    """Your queued message old changed into text in its place (↑ in the field, #4052). False when there is none to
    change, or its turn has taken it already: text goes as a new message, which an empty one can't. whose: the
    session, as the error names it"""
    if old and sid and runs.replace_queued(sid, old, text):
        return True
    if not text.strip():
        raise ValueError(f"{whose} has taken it already: it can't be taken back.")
    return False


def give(sid, text, address, start, before=None):
    """To the turn that runs, typed into the terminal that shows the session (address), else start()'s turn with it;
    {typed, queued, sent}, with what start() answers. before(text): what a running turn gets in its place"""
    if sid and runs.running(sid):
        queued = runs.say(sid, before(text) if before else text) == "queued"
        return {"typed": False, "queued": queued, "sent": not queued}
    if address:
        import work     # here: it imports this file
        work.companion()
        import control
        control.type_text(address, text, True, sid)
        return {"typed": True, "queued": False}
    out = start()       # typed too, when a terminal shows it after all (work.in_its_terminal, #4708)
    return {**out, "typed": out.get("typed", False), **runs.went(out)}
