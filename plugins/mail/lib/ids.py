#!/usr/bin/env python3
"""The ids Mail's commands take (a message's, a thread's, a draft's), checked before they reach notmuch (Dashboard
#1859).

An id used to be glued into an infix query as text, so one id could be a whole query: `thread:0 or tag:inbox` archived
the entire inbox, and a draft "id" with a quote in it sent one draft and deleted all of them. Now an id given to a
command must have the exact form of one, finds exactly one message or thread, and goes to notmuch as a quoted string
of the s-expression syntax, where nothing in it is syntax. Ids read back from the database go the same way (message):
a stranger's Message-ID may hold a quote.

    thread:0000000000000005     a thread: "thread:" and notmuch's 16 hex digits
    local@domain                a message: its Message-ID without < >; no spaces, quotes, parentheses, backslashes,
                                angle brackets or * (a wildcard elsewhere)
    notmuch-sha1-<40 hex>       a message that had no Message-ID, named by notmuch
"""

import re
import subprocess

BATCH = 200              # messages named in one s-expression, and its bytes: an argument has a limit (128 KiB on x86,
BATCH_BYTES = 64 * 1024  # 512 on 16k pages)

THREAD = re.compile(r"thread:([0-9a-f]{16})")
_ATOM = r'[^\s"()\\*<>@\x00-\x1f\x7f]'
MESSAGE = re.compile(rf"{_ATOM}{{1,500}}@{_ATOM}{{1,500}}|notmuch-sha1-[0-9a-f]{{40}}")


def string(text):
    """A string of the s-expression syntax."""
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def message(mid):
    """The s-expression that finds a message by its id, as the database has it (unchecked: it is quoted). Taken as it
    is: `notmuch search --output=messages` prints "id:" before each, which printed() takes off, once. Not here too, as
    a stranger's Message-ID may itself start with "id:", and would become another message's (#5828)."""
    return f"(id {string(mid)})"


def printed(out):
    """The ids in what `notmuch search --output=messages` printed: one a line, "id:" before each. Split at line feeds
    only: split() and splitlines() also cut at control characters and no-break spaces, which a Message-ID may hold, and
    <x\\x1fid:victim@b.c> would then give victim@b.c (#5828)."""
    return [line.removeprefix("id:") for line in out.split("\n") if line]


def messages(mids):
    return f"(or {' '.join(map(message, mids))})"


def batches(mids):
    """messages() for any number of ids: s-expressions of at most BATCH of them, each short enough for one argument.
    All of them in one stopped a folder's delete between moving and tagging some 1500 messages (#5829)."""
    return any_of([message(m) for m in mids])


def any_of(terms):
    """What any of the s-expressions finds, as few "(or …)"s as fit one argument each."""
    groups, size = [], 0
    for t in terms:
        n = len(t.encode("utf-8", "surrogateescape")) + 1
        if not groups or len(groups[-1]) == BATCH or size + n > BATCH_BYTES:
            groups.append([])
            size = 0
        groups[-1].append(t)
        size += n
    return [f"(or {' '.join(g)})" for g in groups]


def term(ident, threads=True):
    """A message's or (with threads) a thread's id as given to a command, as an s-expression; ValueError if it isn't
    one."""
    ident = ident if isinstance(ident, str) else ""
    m = THREAD.fullmatch(ident)
    if m and threads:
        return f"(thread {string(m.group(1))})"
    if not ident.startswith("thread:") and MESSAGE.fullmatch(ident):
        return f"(id {string(ident)})"   # as given: "id:x@y" isn't x@y's id
    kind = "a message's or a thread's id (thread:…)" if threads else "a message's id"
    raise ValueError(f"{ident!r} isn't {kind}: give one id as mail_search or mail_thread gave it, nothing else")


def notmuch(*args):
    return subprocess.run(["notmuch", *args], capture_output=True, text=True, check=True).stdout


def one(ident, threads=True):
    """term(), for an id that finds exactly one message or thread: none is LookupError, more than one ValueError."""
    return single(ident, term(ident, threads), threads)


def exact(ident):
    """A message's id as the database gave it, quoted whatever it holds; a thread's as term() takes it. For an undo
    that takes back what a command printed (archive's ids, #1881): a stranger's Message-ID may have a `*`, a quote or
    parentheses, which term() refuses, and one such id mustn't keep a whole archiving from being undone. It still
    finds exactly one message, so it is never a query."""
    if not isinstance(ident, str) or not ident.strip() or ident.startswith("thread:"):
        return one(ident)
    return single(ident, f"(id {string(ident)})", threads=False)


def single(ident, query, threads):
    output = "--output=threads" if query.startswith("(thread ") else "--output=messages"
    found = int(notmuch("count", output, "--exclude=false", "--query=sexp", query).strip() or 0)
    if not found:
        raise LookupError(f"No {'message or thread' if threads else 'message'} {ident} (it may have been deleted, "
                          "or not synced yet)")
    if found > 1:
        raise ValueError(f"{ident} finds {found} {output.removeprefix('--output=')}, not one: nothing done")
    return query
