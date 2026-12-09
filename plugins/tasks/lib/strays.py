#!/usr/bin/env python3
"""Commits a task's worktree made on a detached HEAD and left behind (#4843, from review #4697). A run that commits
there and then goes back (git switch task/N) has HEAD on its branch again, so worktree.off_branch() saw nothing, but
the commits are only in the worktree's own HEAD reflog: Done's `git worktree remove` deletes that reflog, and git's gc
the commits after it.

So: the commits HEAD's reflog reaches that no branch or tag does, that were never on the task's branch (its reflog:
an amend, a reset or a rebase there left them on purpose, or land's rebase did) and that nothing in the branch it lands
in or the task's branch stands for. Stands for: the same patch (patch-id, `git log --cherry-mark`), or the same author,
author date and subject, as a rebase, a cherry-pick or an amend keeps them: the commits a rebase made while HEAD was detached
(land's when it lands the branch as one merge instead, an aborted one, a squash's steps) are copies of the branch's."""

import subprocess

from worktree import git, git_dir

ZERO = "0" * 40


def heads(wt):
    """The commits the worktree's HEAD has been at, newest first, from its reflog file (no git call can read only the
    worktree's own: --reflog takes the shared refs' too)"""
    try:
        lines = (git_dir(wt) / "logs" / "HEAD").read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, ValueError):   # no git folder at all
        return []
    out = []
    for line in reversed(lines):
        parts = line.split(" ", 2)
        if len(parts) == 3 and parts[1] != ZERO and parts[1] not in out:
            out.append(parts[1])
    return out


def branch_tips(wt, branch):
    """Every commit the task's branch has been at, from its reflog (in the repo's common git folder)"""
    p = git(wt, "reflog", "show", "--format=%H", f"refs/heads/{branch}", "--", check=False)
    return p.stdout.split() if p.returncode == 0 else []


def present(wt, shas):
    """Those still in the object store: gc may have pruned a reflog's oldest, and rev-list stops on a missing one"""
    if not shas:
        return []
    r = subprocess.run(["git", "-C", str(wt), "cat-file", "--batch-check=%(objectname) %(objecttype)"],
                       input="".join(s + "\n" for s in shas), capture_output=True, text=True, timeout=60)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.endswith(" commit")]


def strays(wt, branch, into):
    """The worktree's detached commits that removing it would lose, oldest first, as "<short> <subject>" lines"""
    tips = present(wt, heads(wt))
    if not tips:
        return []
    keep = present(wt, branch_tips(wt, branch))
    p = git(wt, "rev-list", "--topo-order", "--reverse", *tips, "--not", "--branches", "--tags", *keep, check=False)
    found = p.stdout.split() if p.returncode == 0 else []
    if not found:
        return []
    found = set(found) - copies(wt, found, [into, branch])
    if not found:
        return []
    out = git(wt, "log", "--no-walk=sorted", "--reverse", "--format=%H %h %s", *found)
    return [line.split(" ", 1)[1] for line in out.splitlines()]


def copies(wt, found, sides):
    """Those of found that a commit on one of sides (since they parted) stands for: the same patch, or the same author,
    author date and subject (a run's commits in the same second share the first two)"""
    # The tips of found's chains: a commit of found that is no other's parent
    parents = set(git(wt, "log", "--no-walk", "--format=%P", *found).split())
    tops = [c for c in found if c not in parents]
    same = set()
    for side in sides:
        for top in tops:
            p = git(wt, "log", "--left-right", "--cherry-mark", "--format=%m %H %an <%ae> %ad %s", "--date=raw",
                    f"{side}...{top}", check=False)
            if p.returncode:
                continue
            authored, mine = set(), []
            for line in p.stdout.splitlines():
                mark, sha, who = line.split(" ", 2)
                if mark == "=" and sha in found:
                    same.add(sha)
                elif mark == "<" or mark == "=":
                    authored.add(who)
                elif mark == ">":
                    mine.append((sha, who))
            same.update(sha for sha, who in mine if who in authored)
    return same
