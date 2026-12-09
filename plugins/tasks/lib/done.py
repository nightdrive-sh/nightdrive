#!/usr/bin/env python3
"""`tasks done`. The user's marks the task done; Claude's (its tool, a Claude session's shell) leaves it open and ready, in
Needs you until the user has looked and marked it done (#4054). A task with open tasks inside waits for them
(inner_done.py, #4084): Claude's done leaves it open and out of Needs you, the user's asks first (--with-inner marks them
done too), and the last one's done puts the task they are in in Review. One done by the run of a task it is inside, with
no session of its own, is done at once: the user checks the run's own task.

The questions, git and what is told of it are outside the tasks' lock (store.locked, #4691): asked() looks and asks,
close() reads the task again under the lock and refuses if there is now more to say yes to.
"""

from datetime import datetime

import done_held
import inner_done
import numbering
import outside
import plan
import pm_news
import repeat
import signal_emit
import steps
import store
import track
import waits_for
import work


def cmd_done(a):
    import cli          # cli imports this module: its change answer is read when the command runs
    after = waits_for.parse(a.waits_for)
    claude = signal_emit.by() == "claude"
    if after and not claude:
        raise ValueError("--waits-for is Claude's done (or tasks edit's): the user's Done marks it done.")
    if claude:
        with store.locked():
            said = by_claude(a, after)
        if said:
            return cli.changed(*said.pop("change"), a, said.pop("verb"), said.pop("topic"), **said)
    agreed = asked(a)
    with store.locked():
        c = close(a, agreed)
    lst, _, task = c["closed"][0]
    # The rest of the change's signals (changed() sends the task's own): a rule may follow any of them
    for l, _, t in c["nexts"]:
        signal_emit.change("task.added", cli.row(l, t, datetime.now()))
    for l, _, t in c["closed"][1:] + c["up"] + c["freed"]:
        signal_emit.change("task.done" if store.is_done(t) else "task.ready", cli.row(l, t, datetime.now()))
    if not claude:
        let_go(c["closed"])
    for _, _, t in c["closed"]:
        if numbering.number(t):      # its worktree goes once its branch has landed (#3905)
            work.tidy(only=numbering.number(t))
    if not claude:
        pm_news.user_done(c["closed"], c["freed"], c["waited"])
    inner = len(c["closed"]) - 1
    outcome = ("done, with its " + inner_done.count(inner) if inner
               else f"done, as a piece of #{numbering.number(c['above'][2])}'s run" if claude else "done")
    outcome += repeat.said(c["nexts"])
    return cli.changed(lst, task, c["sid"], a, outcome[0].upper() + outcome[1:], "task.done", outcome=outcome,
                       open_inside=0, closed_inside=inner, review=numbering.number(c["up"][0][2]) if c["up"] else 0,
                       **repeat.reply(c["nexts"]))


def open_task(ref):
    lst, path, task = store.find(ref)
    if store.is_done(task):
        raise ValueError(f"{task.get('SUMMARY')!r} is done already.")
    return lst, path, task


def by_claude(a, after):
    """Claude's done of a task the user is to check: changed() gets what it returns. None for one that is done at once"""
    lst, path, task = open_task(a.id)
    every = store.load()
    left = inner_done.open_inside(task, every)
    if not left and inner_done.by_its_run(task, every):
        return None
    sid = store.snapshot([path])
    outside.note(task, numbering.number(task), own=task.get(work.SESSION))
    if left:
        # A plan split into tasks (#4121): Plan ready in Needs you for the user's Accept plan, unless they have
        # accepted it already; either way it goes to Review once the last task inside is done
        track.set_waiting(task, "", by=0)    # it waits for its tasks inside now, or for Accept plan
        track.set_ready(task, False)
        fresh = not plan.accepted(task)
        if fresh:
            plan.set_ready(task, True)
        waits, topic = f"waits for its {inner_done.count(len(left))}", None
        outcome = f"plan ready for the user's Accept plan; then it {waits}" if fresh else waits
        verb = (("Plan ready, for the user to accept: then it" if fresh else "Not ready yet: it")
                + f" {waits}, and goes to Review for the user's Done once the last of them is done")
    else:
        track.set_ready(task, True)
        # Nothing open inside: no plan waits for Accept plan, which the user's Done would otherwise be (#4872); with
        # nothing inside at all, no effort either
        if inner_done.inside(task.get("UID"), every):
            plan.set_ready(task, False)
        else:
            plan.clear(task)
        waits_for.put(task, after, every)       # Ready once those are done (#4369)
        held, topic = waits_for.open_of(task, waits_for.open_numbers(every)), "task.ready"
        said = waits_for.words(held) + ", then in Review" if held else "in Review"
        outcome, verb = said[0].lower() + said[1:], said[0].upper() + said[1:] + ", for the user to check and mark done"
    store.save(path, task)
    store.settle(sid)
    return {"change": (lst, task, sid), "verb": verb, "topic": topic, "outcome": outcome, "open_inside": len(left),
            "review": 0}


def left_by(task, every):
    """What a Done of it needs a yes to: its steps not ticked, the tasks open inside it, why it waits"""
    return ({(s["text"], s["cmd"]) for s in steps.open_steps(task)}
            | {x[2].get("UID") for x in inner_done.open_inside(task, every)} | {track.waiting(task)} - {""})


def let_go(closed):
    """The user's Done ends a session Claude is kept in for its background commands (#4708), as a project manager's End
    session does: a server it started would run on in a worktree tidy removes, with no tile left to Stop it. Before
    tidy, so the worktree is free. A turn still running is the window's question, not this"""
    import runs
    for _, _, t in closed:
        sid = t.get(work.SESSION)
        try:
            if sid:
                runs.let_go(sid)
        except (OSError, ValueError):
            pass        # done all the same: tidy keeps a worktree something works in


def asked(a):
    """Done's questions, as the window's: refused when one is answered no. What they were about, for close()"""
    _, _, task = open_task(a.id)
    n, every = numbering.number(task), store.load()
    todo, left = steps.open_steps(task), inner_done.open_inside(task, every)
    # Steps of the user's own not ticked (#4205): yes ticks them
    if todo and not a.steps_done and not steps.ask(n, todo):
        raise ValueError(f"#{n} has {steps.count(len(todo))} not ticked ({todo[0]['text']}"
                         f"{' …' if len(todo) > 1 else ''}): `tasks done --steps-done {n}` ticks them and marks it done.")
    if left and not a.with_inner and not inner_done.ask(n, left):
        raise ValueError(f"#{n} has {inner_done.count(len(left))}, which a done task would leave open: "
                         f"`tasks done --with-inner {n}` marks them done too.")
    # Something still waits for the user (#4303): its run's files uncommitted in the project's own folder, or the
    # task's waiting set. Done asks first, as the window's does (it gives --anyway once the user said yes)
    held = [] if a.anyway else done_held.waits_still(task)
    if held and not done_held.ask_anyway(n, held):
        raise ValueError(f"#{n} still waits: {'; '.join(held)}. `tasks done --anyway {n}` marks it done all the same.")
    return left_by(task, every)


def close(a, agreed):
    """The task done, with those inside it, and what that changes in others. Returns what to tell of it"""
    lst, path, task = open_task(a.id)
    every = store.load()
    n = numbering.number(task)
    if left_by(task, every) - agreed:
        raise ValueError(f"#{n} changed meanwhile and has more to do or waits for you: nothing was marked done. "
                         "Look at it and mark it done again.")
    closed = [(lst, path, task)] + inner_done.open_inside(task, every)
    above = inner_done.up(task, every)
    nexts = repeat.follow(closed, every)    # a repeating task's next time (#4181), in the snapshot so Undo takes it away
    # The next times are open work inside the task above, which waits for them rather than going to Review (#4694)
    up = inner_done.review(task, every + nexts, {x[2].get("UID") for x in closed})
    up = [up] if up else []
    waited = {numbering.number(x[2]): waits_for.of(x[2]) for x in every}       # release clears it: for the PM's line
    freed = waits_for.release([numbering.number(x[2]) for x in closed], every)    # Ready again (#4369)
    sid = store.snapshot([p for _, p, _ in closed + up + nexts + freed])
    outside.note(task, n, own=task.get(work.SESSION))
    if steps.open_steps(task):
        steps.tick(task)
    for _, _, t in closed:
        inner_done.close(t)
    for _, p, t in closed + up + freed + nexts:
        store.save(p, t)
    store.settle(sid)
    return {"closed": closed, "above": above, "up": up, "nexts": nexts, "freed": freed, "waited": waited, "sid": sid}
