#!/usr/bin/env python3
"""Landing a task's branch in git (#3905, worktree.py's worktrees): rebased onto the branch its checkout had out when
it was made, then fast-forwarded there, never pushed. What landing.py remembers and unlands is Tasks' side.

Review #4655 found a landing that said it had landed and lost work, fixed here (#4697):
- A run that merged dev and fixed a caller inside the merge commit: `git rebase --rebase-merges` redoes a merge from
  scratch, so once dev had moved the fix was gone, without a conflict. So the branch's merge with the checkout's
  branch is worked out first (`git merge-tree`): when the rebase gives another tree, or stops where the merge doesn't,
  the branch goes back to its tip and lands as one merge commit of that tree.
- After `tasks unland` the landed commits are still in dev's history, so a rebase took only what came after them, and
  took the reverted work out of the run's worktree too. Unland's reverts are undone first, on top of the checkout's
  branch ("Reland #N" commits), and the branch rebased onto them.
- A worktree whose HEAD isn't the task's branch (git switch --detach, another branch) would have its HEAD rebased and
  the branch landed without the commits made there: it refuses (worktree.off_branch).
- `git merge` overwrites an ignored file in the checkout's way (a private *local* file) by default:
  --no-overwrite-ignore stops it there with the file's name.

Review #4655 again (#4699): the landing is written down before its merge (intend, landing.intend) and confirmed by
the caller after it, and Hyprland is reloaded only once all that is done (work_cli): a Land killed in between had
landed with nothing recorded. The caller holds the repo's land lock (land_lock.py); a branch moved meanwhile by
something else (a commit in the checkout) gets one more rebase rather than git's "Diverging branches".
"""

import os
from pathlib import Path

from worktree import LAND_FROM, Conflict, check_out, forget_taken_back, git, info


def land(wt, n, intend=None, again=True):
    """Task n's branch into its checkout's branch: rebased onto it (merges kept) or merged as a whole, then
    fast-forwarded there. Stops with what to do when the worktree has uncommitted changes or another HEAD out, a
    rebase stops on a conflict the merge has too (Conflict, left in progress for the run to resolve), or the checkout's
    own changes (or ignored files) are in the way. intend({checkout, base, before, full}) is called just before the
    merge; again: the checkout's branch moved during the rebase, so it is rebased once more."""
    i = info(wt, n)
    check_out(i, n)
    if os.path.isdir(git(wt, "rev-parse", "--path-format=absolute", "--git-path", "rebase-merge")):
        raise ValueError(f"A rebase is in progress in {wt}: resolve it (git rebase --continue) or abort it first.")
    if i["off_branch"]:
        raise ValueError(i["off_branch"])
    if git(wt, "status", "--porcelain"):
        raise ValueError(f"{wt} has uncommitted changes: commit them to {i['branch']} first (or drop them).")
    if not i["commits"]:
        return dict(i, landed=False, reason=f"{i['branch']} has nothing that {i['base']} doesn't have.")
    # The branch's tip before the rebase, so the old hashes can be told their new ones (rewritten()). Kept on disk
    # until it lands: after a conflict the run finishes the rebase by hand and lands again, by then on new hashes only.
    kept = Path(git(wt, "rev-parse", "--path-format=absolute", "--git-path", LAND_FROM))
    old_tip = kept.read_text().strip() if kept.is_file() else git(wt, "rev-parse", i["branch"])
    kept.write_text(old_tip + "\n")
    base_at = git(wt, "rev-parse", i["base"])
    onto = relands(wt, i, n)
    tip = git(wt, "rev-parse", i["branch"])     # old_tip, or a rebase resolved by hand since: what a merge keeps
    expect = merged_tree(wt, onto, tip)
    reworked = [] if expect else reworked_merges(wt, onto, tip)
    if reworked:    # nothing to check the rebase against, and it would redo them without their own changes
        raise ValueError(f"{i['branch']} conflicts with {i['base']} and has merges with changes of their own "
                         f"({', '.join(reworked)}), which a rebase would drop: merge {i['base']} into it in {wt} "
                         f"(git merge {i['base']}), resolve the conflict there and commit, then land again.")
    merged = False
    p = git(wt, "rebase", "--rebase-merges", "--onto", onto, i["base"], check=False)
    if p.returncode:
        files = git(wt, "diff", "--name-only", "--diff-filter=U").splitlines()
        if not files or expect:     # another reason, or the merge as a whole has no conflict: leave nothing half done
            git(wt, "rebase", "--abort", check=False)
            if not expect:
                raise ValueError((p.stderr or p.stdout).strip())
        else:
            raise Conflict(f"Rebasing {i['branch']} onto {i['base']} stopped on a conflict in: {', '.join(files)}. "
                           f"Resolve them in {wt}, `git add` them and `git rebase --continue`, then land again "
                           f"(or `git rebase --abort`). Ask the user when the right resolution isn't clear.")
    if expect and (p.returncode or git(wt, "rev-parse", f"{i['branch']}^{{tree}}") != expect):
        as_merge(wt, i, n, onto, tip, expect)
        merged = True
    check_out(i, n)     # again: the rebase took a while, and the checkout may have switched meanwhile
    before = git(i["checkout"], "rev-parse", "HEAD")
    if before != base_at and again:     # moved meanwhile: the fast-forward would stop on it
        return land(wt, n, intend, again=False)
    if intend:
        intend({"checkout": i["checkout"], "base": i["base"], "before": before,
                "full": git(wt, "rev-parse", i["branch"])})
    p = git(i["checkout"], "merge", "--ff-only", "--no-overwrite-ignore", i["branch"], check=False)
    if p.returncode:
        raise ValueError(f"{i['checkout']} didn't take {i['branch']}: " + (p.stderr or p.stdout).strip())
    kept.unlink(missing_ok=True)
    forget_taken_back(wt)
    # The rebase gave the commits new hashes: these are the ones now in the checkout
    log = git(i["checkout"], "log", "--format=%h %s", f"{before}..HEAD")
    full = git(i["checkout"], "rev-parse", "HEAD")
    # before and full: what `tasks unland` reverts (landing.py, #3921)
    return dict(i, landed=True, commits=log.splitlines(), head=full[:9], before=before, full=full, merged=merged,
                relanded=i["taken_back"], rewritten=rewritten(i["checkout"], old_tip, before, full))


def merged_tree(wt, onto, branch):
    """The tree of onto merged with branch as a whole, "" when that merge has a conflict"""
    p = git(wt, "merge-tree", "--write-tree", "--no-messages", onto, branch, check=False)
    return p.stdout.split("\n")[0].strip() if p.returncode == 0 else ""


def reworked_merges(wt, onto, tip):
    """The merges tip has that onto lacks whose result differs from git's own merge of their parents (a fix made in
    the merge, a conflict resolved): --rebase-merges redoes a merge from scratch, without them"""
    p = git(wt, "log", "--merges", "--remerge-diff", "--format=%x01%h", tip, "--not", onto, check=False)
    out, cur = [], None
    for line in p.stdout.splitlines() if p.returncode == 0 else []:
        if line.startswith("\x01"):
            cur = line[1:]
        elif line.strip() and cur and cur not in out:
            out.append(cur)
    return out


def as_merge(wt, i, n, onto, tip, tree):
    """The branch back at its tip, then one merge commit of it into onto (onto its first parent, so the checkout's
    branch reads as before): the rebase would have lost or redone what the merge keeps"""
    git(wt, "reset", "-q", "--keep", tip)
    message = (f"Land #{n}: merge {i['branch']} into {i['base']}\n\nRebased, it would have come out different from "
               f"this merge (a change made in a merge commit), so it lands as it is.\n\n(#{n})")
    commit = git(wt, "commit-tree", tree, "-p", onto, "-p", tip, "-m", message)
    git(wt, "merge", "-q", "--ff-only", "--no-overwrite-ignore", commit)


def relands(wt, i, n):
    """The checkout's branch's tip, with unland's reverts of the task's landings undone on top of it when its branch
    doesn't have them yet: one commit each, the last revert first. The rebase puts the branch on them. Nothing is
    written into a branch here: an unused commit is git's to tidy."""
    cur = git(wt, "rev-parse", i["base"])
    for r in reversed(i["taken_back"]):
        p = git(wt, "merge-tree", "--write-tree", "--name-only", "--no-messages", f"--merge-base={r}", cur, f"{r}^",
                check=False)
        lines = p.stdout.split("\n")
        if p.returncode:
            files = [x for x in lines[1:] if x.strip()]
            raise ValueError(f"Bringing back #{n}'s work taken back in {r[:9]} conflicts with what came after it in: "
                             f"{', '.join(files) or (p.stderr.strip() or 'git merge-tree failed')}. In {wt}, merge "
                             f"{i['base']} (git merge {i['base']}), then undo the unland there (git revert {r}: its "
                             f"message names it), resolve and commit, then land again.")
        # Its full hash in the message: worktree.taken_back() knows the branch has undone it by that
        message = (f"Reland #{n}: undo {r[:9]}\n\nWhat `tasks unland` took back in {r} lands again with its "
                   f"branch.\n\n(#{n})")
        cur = git(wt, "commit-tree", lines[0].strip(), "-p", cur, "-m", message)
    return cur


def rewritten(top, old_tip, before, after):
    """{old hash: new hash} of the commits the rebase rewrote (full hashes), for the notes that name them (rehash.py,
    #3927): a commit keeps its author, author date and message through a rebase, so those pair them. One whose twin
    isn't found (dropped as empty, or two alike) is left out."""
    def commits(*revs):
        out = git(top, "log", "--format=%H%x00%an%x00%ad%x00%B%x1e", "--date=raw", *revs)
        rows = {}
        for rec in filter(str.strip, out.split("\x1e")):
            h, key = rec.strip("\n").split("\x00", 1)
            rows.setdefault(key, []).append(h)
        return rows
    try:
        old, new = commits(old_tip, "--not", after), commits(f"{before}..{after}")
    except ValueError:   # the tip kept is gone (a gc): the notes keep what they say
        return {}
    return {o[0]: new[k][0] for k, o in old.items() if len(o) == 1 and len(new.get(k, [])) == 1 and o[0] != new[k][0]}
