#!/usr/bin/env python3
"""What the user gave a task or a project manager, noted wherever the user or Claude writes to one (a message, an
answer, a task's title or note): its mails (given_mail.py, #4624) and its files (given_files.py, #4702), which a
session on another computer may read or get, and nothing else of this computer's."""

import given_files
import given_mail
import runs

of_task = given_mail.of_task
of_pm = given_mail.of_pm


def note(who, text, before=""):
    given_mail.note(who, text, before)
    given_files.note(who, text, before)


def answered(who, ask, chosen, said):
    given_mail.answered(who, ask, chosen, said)
    given_files.answered(who, ask, chosen, said)


def answer(who, sid, allow, chosen=(), said="", request=None):
    """runs.answer, with what the user's words give noted against the question they answered. Before the answer is
    written when the card named it (request): the mirror sends it at once, with only the files given by then. Never
    against another or none: a choice of Claude's would read as the user's own words (#4702)"""
    seen = runs.asking(sid)
    if request is not None and seen and seen.get("id") == request:
        answered(who, seen, chosen, said)
        return runs.answer(sid, allow, chosen, said, request)
    ask = runs.answer(sid, allow, chosen, said, request)
    answered(who, ask, chosen, said)
    return ask
