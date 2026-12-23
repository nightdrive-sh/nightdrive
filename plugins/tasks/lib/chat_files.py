#!/usr/bin/env python3
"""The pictures and files pasted or dropped into an app's own conversation (chat.py, #5810). The app's `chat paste` keeps
them in Tasks' folder of pasted files, `pasted/chat-<app>/` (claude_chat.paste_command), and the thread shows them from
there, so they stay as long as the conversation does: what is sent in it is noted in chats.json ("pasted", beside its
session), and `chat new`, which ends it, deletes them. A picture may be of anything on the user's screen: it isn't left
behind. Noted as it is sent, not read from the transcript later, which the thread shows cut.

An answer to Claude's question takes words alone, so its pictures follow it as a message (with_answer), when the
conversation can't read them by their path."""

import json

import given_files
import given_mail
import message_pictures
import paste
import runs


def own(text):
    """The files of an app's conversation the text names: never another path, which `new` would delete"""
    root = paste.PASTED.resolve()
    out = []
    for path in given_files.refs(text):
        f = paste.Path(path).resolve()
        if f.is_relative_to(root) and len(f.relative_to(root).parts) == 2 and f.parent.name.startswith("chat-"):
            out.append(str(f))
    return out


def of(row):
    got = row.get("pasted") if isinstance(row, dict) else None
    return [p for p in got if isinstance(p, str)] if isinstance(got, list) else []


def forget(files, others):
    """Deletes an ended conversation's files, but not one that another conversation (others: their rows) was sent too"""
    kept = {p for r in others for p in of(r)}
    for path in own("\n".join(f"[File: {p}]" for p in files)):     # looked at again: chats.json is only a file
        if path not in kept:
            paste.Path(path).unlink(missing_ok=True)


def answered(ask, chosen, said):
    """The pasted files the user's answer names: not one Claude's own words name, as a choice of its they pick is
    (given_files.answered's rule): it could have itself given any picture, or another app's deleted"""
    theirs = own(given_mail.words(ask.get("input")))
    return [p for p in own("\n".join([*chosen, said or ""])) if p not in theirs]


def with_answer(sid, paths):
    """The pictures an answer names, as a message to the turn that asked: before the answer, so Claude has them at its
    next step, which the answer starts"""
    try:
        spec = json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    marks = [f"[Image: {p}]" for p in paths if paste.Path(p).suffix.lower() in paste.PICTURES]
    if marks and message_pictures.wanted(spec):
        runs.say(sid, "\n\n".join(marks))
