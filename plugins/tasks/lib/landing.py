#!/usr/bin/env python3
"""Landing a task's branch (#3921, #4066): its project's Land setting, whether a call asks on the card, what waits to
land, the landings remembered, and `tasks unland` that takes them back.

Jari 30.11.: a card for every landing loses its meaning when there are dozens a day, and the run asks in its thread
as well. So a run lands its own task's branch without the card (tasks_land is a change, with Undo). Jari 1.12.
(#4066): the run's question (Try or Land, AskUserQuestion) timed out after an hour and left only text. So a run asks
nothing: it ends, and the task waits in Needs you with Try and Land buttons (mark_waiting, `tasks land --ready`) for as
long as it takes; where the project's Land is auto, it lands by itself once the tests and checks pass and says so.
Another task's branch, or a session that isn't a task's run, still asks on the card.

    land.json (~/.config/nightdrive/tasks): {list id: "auto"}, this computer's like the folders; ask when not there
    land-word.json (the same folder): {list id: word}, the Land button's own word (#3991); else one made from the
    checkout's branch: "Vie main-haaraan" ("Vie deviin" for dev), "Land in main" in English

Jari 30.11. (#3991): only Nightdrive lands in dev; a project on main asked "Vie deviin" all the same. So the run's first
prompt names its branch and the button's word, and a project can have a word of its own ("Julkaise").
    landed.json (~/.local/state/nightdrive/tasks): {number: [{checkout, base, before, head, commits, unlanded}]}

Unland reverts a task's landings in its checkout's branch, newest first, one commit each, never pushed. The revert is
a three-way merge of the checkout's branch with the state before the landing, the landing's head as the base
(`git merge-tree --merge-base`): commits that came after it stay, merges inside it are no trouble, and nothing is
written until it is whole. A conflict stops it with the files. The task's worktree keeps the reverts: its next Land
undoes them before its own commits, so the work taken back lands again with them (lander.py, #4697).
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import folders
import hypr_reload
import numbering
import remote
import store
import worktree

CONFIG = store.CONFIG    # ~/.config/nightdrive/tasks, a test folder's own beside it
MODES = CONFIG / "land.json"
WORDS = CONFIG / "land-word.json"
LANDED = store.STATE / "landed.json"
ASK, AUTO = "ask", "auto"


# The project's setting

def stamp():
    """Now in UTC with its offset (#4709): build.py compares it with a build's start, and a local time without one
    came out wrong in the hour that repeats when the clocks go back"""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def modes():
    try:
        return json.loads(MODES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mode(lst):
    return AUTO if modes().get(lst["id"]) == AUTO else ASK


@store.locked()
def set_mode(lst, value):
    if value not in (ASK, AUTO):
        raise ValueError(f"Land is {ASK} or {AUTO}, not {value!r}.")
    every = modes()
    if value == AUTO:
        every[lst["id"]] = AUTO
    else:
        every.pop(lst["id"], None)
    store.write(MODES, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


# The Land button's word (#3991)

def words():
    try:
        return json.loads(WORDS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def own_word(lst):
    """The project's own word for the Land button, "" when it has none"""
    return str(words().get(lst["id"], "")).strip()


@store.locked()
def set_word(lst, text):
    """text "" goes back to the word made from the branch"""
    text = " ".join(text.split())
    if len(text) > 40:
        raise ValueError("The Land button's word is a few words at most (40 characters).")
    every = words()
    if text:
        every[lst["id"]] = text
    else:
        every.pop(lst["id"], None)
    store.write(WORDS, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


def default_word(base, lang="fi"):
    """The button's word made from the branch it lands in: dev's Finnish illative reads naturally, any other branch
    gets the -haaraan form, which fits every name"""
    if lang != "fi":
        return f"Land in {base}"
    return "Vie deviin" if base == "dev" else f"Vie {base}-haaraan"


def word(lst, base, lang="fi"):
    return (own_word(lst) if lst else "") or default_word(base, lang)


# What waits to land (#4066)

def mark_waiting(rows, lists):
    """Each open task whose worktree's branch has commits its checkout's branch lacks gets to_land (how many),
    land_word (its Land button's word), land_at (its last commit's time, ms: when it began to wait, #4083) and to_try
    (whether its row has Try: not for a branch of documentation alone, #4187):
    Needs you's "Vie deviin?" with Try and Land, on its row and page. lands: one {repo, to_land, land_word, land_at,
    to_try} per repo whose branch waits (#4212: a task with worktrees in two repos has a Land button for each, the
    repo in its word, and the top-level fields are the first's). rows: cli.py's rows; lists: {list id: list}. A repo
    git can't read leaves its rows as they are."""
    try:
        ahead = worktree.waiting()
        counts = repo_counts()
    except (OSError, ValueError):
        return rows
    for r in rows:
        got = ahead.get(r.get("number") or 0)
        if got and not r["done"]:
            r.update(waiting_fields(lists.get(r["list_id"]), got, counts.get(r["number"], 1) > 1))
    return rows


def repo_counts():
    """{number: how many repos it has a worktree in}"""
    out = {}
    for _, n in worktree.every():
        out[n] = out.get(n, 0) + 1
    return out


def waiting_fields(lst, got, many):
    """A waiting task's to_land, land_word, land_at, to_try and lands, from worktree.waiting()'s entries for it.
    many: it has worktrees in more than one repo, so each word names its repo ("Vie main-haaraan · nightdrive-companion")
    even when only one still waits: the button says which it lands. The project's own word is its own repo's only."""
    home = folders.folder(lst) if lst else ""
    lands = []
    for commits, base, at, wt in got:
        repo = worktree.repo_of(wt)
        text = word(lst, base) if not many or mine(home, wt) else default_word(base)
        lands.append({"repo": repo, "to_land": commits, "land_word": f"{text} · {repo}" if many else text,
                      "land_at": at * 1000, "to_try": tryable(wt, base), "held": held_words(commits, base, repo, many)})
    first = lands[0]
    return {"to_land": first["to_land"], "land_word": first["land_word"], "land_at": min(x["land_at"] for x in lands),
            "to_try": any(x["to_try"] for x in lands), "lands": lands}


def held_words(commits, base, repo, many):
    """"2 commits not in dev" ("… of companion" when it has several repos): the user's Done asks about it, as a done task
    leaves Needs you's Land (#4700). The window's question reads it from lands, the terminal's from done_held.py"""
    return f"{commits} commit{'' if commits == 1 else 's'} not in {base}" + (f" of {repo}" if many else "")


def mine(home, wt):
    """Whether worktree wt is of the project's own repo (its folder is in the checkout wt was made from)"""
    if not home or remote.parse(home):
        return False
    try:
        top = worktree.target(wt)[0]
    except (OSError, ValueError):
        return False
    home, top = os.path.realpath(os.path.expanduser(home)), os.path.realpath(top)
    return home == top or home.startswith(top + os.sep)


def tryable(wt, into):
    import trial    # here: only a waiting branch needs it
    try:
        return trial.tryable(wt, into)
    except (OSError, ValueError):
        return True     # git couldn't tell: Try says itself what there is


# Whether tasks_land asks on the card (the MCP's asks_if)

def asks(n):
    """yes unless the session calling is task n's own run (NIGHTDRIVE_TASK, which turn.py and a --task session
    set): it lands only when the user asks it to in its thread (#4066), or its project lands by itself"""
    own = os.environ.get("NIGHTDRIVE_TASK", "").strip().lstrip("#")
    return "no" if own.isdigit() and int(own) == n else "yes"


# The landings remembered

def every():
    try:
        return json.loads(LANDED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write(kept):
    store.write(LANDED, json.dumps(kept, ensure_ascii=False, indent=1) + "\n")


def row(out, uid, intent=False):
    return {"checkout": out["checkout"], "base": out["base"], "before": out["before"], "head": out["full"],
            "commits": out.get("commits", []), "at": stamp(), "unlanded": "",
            "uid": uid, **({"intent": True} if intent else {})}


@store.locked()
def record(n, out, uid=""):
    """A landing worktree.land made: what unland reverts. uid: the task's, as its number may move (follow())"""
    kept = store.read_json(LANDED)      # one that can't be read isn't written over (#4699)
    kept.setdefault(str(n), []).append(row(out, uid))
    write(kept)


# A landing is written down before its merge and confirmed after it (#4699): a Land killed in between (Tasks' window
# reloading as the landing changed its QML) had merged but left nothing to unland, nor a count for the build. A land
# that never confirms is told by git (settled()).

@store.locked()
def intend(n, out, uid=""):
    """The landing about to be merged (out: checkout, base, before, full): one already intended with that head goes"""
    kept = store.read_json(LANDED)
    rows = [r for r in kept.get(str(n), []) if not (r.get("intent") and r["head"] == out["full"])]
    kept[str(n)] = rows + [row(out, uid, intent=True)]
    write(kept)


@store.locked()
def confirm(n, out, uid=""):
    """The landing intended merged: its commits, and its time now. Found by its head, under whatever number its task
    has by now (follow()); recorded anew when it is gone from the file (removed by hand meanwhile)"""
    kept = store.read_json(LANDED)
    for rows in kept.values():
        for r in rows:
            if r["head"] == out["full"] and r.get("uid", "") == uid:
                if r.get("intent"):
                    r.pop("intent")
                    r.update(commits=out["commits"], at=stamp())
                    write(kept)
                return      # settled() confirmed it already
    kept.setdefault(str(n), []).append(row(out, uid))
    write(kept)


def told(r):
    """An intended landing as git tells it: its commits when its head is in its checkout's branch, None when it isn't
    and no Land holds the repo (it never merged), "" while one does"""
    import land_lock    # here: only a landing left unconfirmed needs it
    top = r["checkout"]
    p = worktree.git(top, "merge-base", "--is-ancestor", r["head"], f"refs/heads/{r['base']}", check=False)
    if p.returncode == 0:
        return worktree.git(top, "log", "--format=%h %s", f"{r['before']}..{r['head']}", check=False).stdout.split("\n")
    if os.path.isdir(top) and not land_lock.busy(top):
        return None     # not in it, or its head unknown (never merged, and tidied by git)
    return ""       # merging now, or git can't tell (the checkout gone): asked again next time


def settled():
    """every(), the landings whose Land died between its merge and its confirm told by git (told()) and written down:
    landed ones confirmed, ones that never merged gone. git runs outside the lock, the change inside it."""
    kept = every()
    known = {r["head"]: told(r) for rows in kept.values() for r in rows if r.get("intent")}
    known = {h: c for h, c in known.items() if c != ""}
    if not known:
        return kept
    with store.locked():
        try:
            kept = store.read_json(LANDED)
        except ValueError:
            return {}
        for n in list(kept):
            rows = []
            for r in kept[n]:
                if r.get("intent") and r["head"] in known:
                    if known[r["head"]] is None:
                        continue
                    r.pop("intent")
                    r["commits"] = [c for c in known[r["head"]] if c.strip()]
                rows.append(r)
            if rows:
                kept[n] = rows
            else:
                del kept[n]
        write(kept)
    return kept


def pending(n, head="", uid=""):
    """Task n's landings not taken back, newest first; head (a prefix of its hash): only that one; uid: not another
    task's that had the number"""
    rows = [r for r in settled().get(str(n), []) if not r.get("unlanded") and not r.get("intent")
            and (not uid or r.get("uid", "") in ("", uid))]
    if head:
        rows = [r for r in rows if r["head"].startswith(head)]
    return rows[::-1]


def card(ref, head=""):
    """What tasks_unland's card shows: the commits it takes back, and from where"""
    _, _, task = store.find(ref)
    n = numbering.number(task)
    rows = pending(n, head, task.get("UID"))
    if not rows:
        raise ValueError(f"#{n} has no landing to take back" + (f" with head {head}." if head else "."))
    return {"Task": f"#{n} {task.get('SUMMARY')}", "From": f"{rows[0]['base']} in {rows[0]['checkout']}",
            "Reverts": "\n".join(c for r in rows for c in r["commits"])}


def unland(ref, head=""):
    """Task n's landings reverted in its checkout's branch: one commit per landing, the checkout fast-forwarded to
    them. Refuses when the checkout has another branch out, a landing isn't in it anymore, or a revert conflicts.
    Under the repo's land lock (land_lock.py), so a Land doesn't move the branch meanwhile; Hyprland reloaded last."""
    import land_lock
    _, _, task = store.find(ref)
    rows = pending(numbering.number(task), head, task.get("UID"))
    if not rows:
        return taken_back(ref, head)    # its refusal
    with land_lock.held(rows[0]["checkout"]):
        out = taken_back(ref, head)     # read again inside: another Unland may have come first
    out["hypr_reloaded"] = hypr_reload.after(out["checkout"], out.pop("start"), out.pop("end"))     # as a landing's
    return out


def taken_back(ref, head):
    _, _, task = store.find(ref)
    n = numbering.number(task)
    rows = pending(n, head, task.get("UID"))
    if not rows:
        raise ValueError(f"#{n} has no landing to take back" + (f" with head {head}." if head else "."))
    top, base = rows[0]["checkout"], rows[0]["base"]
    if any(r["checkout"] != top or r["base"] != base for r in rows):
        raise ValueError(f"#{n} landed in more than one place: unland one at a time (--head).")
    if worktree.base(top) != base:
        raise ValueError(f"{top} has {worktree.base(top)} out, not {base}: switch back to it first.")
    start = cur = worktree.git(top, "rev-parse", "HEAD")
    made = []
    for r in rows:
        if worktree.git(top, "merge-base", "--is-ancestor", r["head"], cur, check=False).returncode:
            raise ValueError(f"{r['head'][:9]} isn't in {base} anymore: nothing of it to take back.")
        p = worktree.git(top, "merge-tree", "--write-tree", "--name-only", "--no-messages",
                         f"--merge-base={r['head']}", cur, r["before"], check=False)
        lines = p.stdout.split("\n")
        if p.returncode:
            files = [x for x in lines[1:] if x.strip()]
            raise ValueError(f"Taking back #{n}'s landing {r['head'][:9]} conflicts with what came after it in: "
                             f"{', '.join(files) or (p.stderr.strip() or 'git merge-tree failed')}. Revert it by hand.")
        message = (f"Unland #{n}: revert {len(r['commits'])} commit{'s' * (len(r['commits']) != 1)}\n\n"
                   + "\n".join(f"Reverts {c}" for c in r["commits"]) + f"\n\n(#{n})")
        cur = worktree.git(top, "commit-tree", lines[0].strip(), "-p", cur, "-m", message)
        made.append(cur)
    # --no-overwrite-ignore: a revert that brings back a file must not overwrite an ignored one there (#4697)
    p = worktree.git(top, "merge", "--ff-only", "--no-overwrite-ignore", cur, check=False)
    if p.returncode:
        raise ValueError(f"{top} didn't take the revert: " + (p.stderr or p.stdout).strip())
    # Its worktree's next Land brings the work back (lander.relands): its commits are in base's history all the same
    wt = worktree.find(n, top, task.get("UID"))
    if wt:
        worktree.keep_taken_back(wt, made)
    with store.locked():
        kept = store.read_json(LANDED)
        for r in kept.get(str(n), []):
            for done, sha in zip(rows, made):
                if r["head"] == done["head"]:
                    r["unlanded"] = sha
        write(kept)
    log = worktree.git(top, "log", "--format=%h %s", f"{start}..HEAD")
    return {"number": n, "checkout": top, "base": base, "commits": log.splitlines(), "lands_again": bool(wt),
            "reverted": [c for r in rows for c in r["commits"]],
            "start": start, "end": cur,      # for Hyprland's reload after it (#4166)
            "head": worktree.git(top, "rev-parse", "--short", "HEAD")}


def follow(uid, old, new, theirs=False):
    """A task renumbered old -> new (numbering.after_pull, under store.locked): its landings here go with it, for its
    unland and land --state, and not to the task that has old now (#4698). One recorded without a uid is its when its
    worktree followed it (theirs). A file that can't be read is left as it is (#4699)."""
    try:
        kept = store.read_json(LANDED)
    except ValueError:
        return
    rows = kept.get(str(old), [])
    going = [r for r in rows if r.get("uid") == uid or (theirs and not r.get("uid"))]
    if not going:
        return
    kept[str(old)] = [r for r in rows if r not in going]
    if not kept[str(old)]:
        del kept[str(old)]
    kept.setdefault(str(new), []).extend(dict(r, uid=uid) for r in going)
    write(kept)
