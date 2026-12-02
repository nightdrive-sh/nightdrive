#!/usr/bin/env python3
"""A task's run in a git worktree of its own (#3905, app/PLAN.md › Worktrees): git's side, nothing of Tasks' own.

Every run used to edit the project's one checkout (~/dotfiles), so a commit question showed other sessions' changes
and unfinished code reached the live desktop at once. Now a run of task N works in
~/.local/share/nightdrive/worktrees/<repo>-N on branch task/N, made from the branch the project's checkout has out
(dev here, main in Deck or Ferry). The run commits there without asking; landing it is the user's yes: rebased onto
that branch and fast-forwarded into the checkout, never pushed. Once the task is done and its branch landed, the
worktree and the branch go.

The worktree's folder keeps the repo's name before the number, so the sandbox, which names itself after a folder
without its `dotfiles-` prefix, runs one called N for it.
"""

import os
import subprocess
from pathlib import Path

import hypr_reload

ROOT = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nightdrive/worktrees"
BRANCH = "task/{n}"
LAND_FROM = "nightdrive-land-from"   # in the worktree's git folder: the branch's tip before a rebase that stopped


class Conflict(ValueError):
    """The rebase stopped on these files: the run resolves them (or asks), then lands again"""


def git(where, *argv, check=True):
    p = subprocess.run(["git", "-C", str(where), *argv], capture_output=True, text=True, timeout=120,
                       stdin=subprocess.DEVNULL)
    if check and p.returncode:
        raise ValueError((p.stderr or p.stdout).strip() or f"git {argv[0]} failed")
    return p.stdout.strip() if check else p


def toplevel(folder):
    """The repo folder is in, or "" when it is in none"""
    p = git(folder, "rev-parse", "--show-toplevel", check=False)
    return p.stdout.strip() if p.returncode == 0 else ""


def ours(path):
    """In a worktree this file makes (in ROOT), whether it is there now or not. Only an absolute path: HOST:PATH
    (remote.py) would resolve inside the caller's folder, which may be a worktree itself"""
    return bool(path) and Path(path).is_absolute() and ROOT.resolve() in Path(path).resolve().parents


def path_for(folder, n):
    """Where task n's worktree of folder's repo goes, and the folder inside it the run works in (the project's
    folder may be one inside its repo)"""
    top = toplevel(folder)
    if not top:
        raise ValueError(f"{folder} isn't in a git repo.")
    wt = ROOT / f"{Path(top).name}-{n}"
    inner = os.path.relpath(os.path.realpath(folder), os.path.realpath(top))
    return top, wt, (wt if inner == "." else wt / inner)


def base(top):
    """The branch the project's checkout has out: the run's branch is made from it and lands in it"""
    name = git(top, "symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    if not name:
        raise ValueError(f"{top} has no branch out (a detached HEAD): a task's branch is made from the one it has.")
    return name


def ensure(folder, n):
    """Task n's worktree of folder's repo, made now when it isn't there: on its branch when it has one (a done task
    resumed after its worktree went), else on a new task/N from the checkout's branch. Returns the folder to work in."""
    top, wt, inner = path_for(folder, n)
    if (wt / ".git").exists():
        return str(inner)
    branch = BRANCH.format(n=n)
    ROOT.mkdir(parents=True, exist_ok=True)
    git(top, "worktree", "prune")   # one removed by hand would still hold its path
    if git(top, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False).returncode == 0:
        git(top, "worktree", "add", str(wt), branch)
    else:
        git(top, "worktree", "add", "-b", branch, str(wt), base(top))
    return str(inner)


def main_of(wt):
    """The project's checkout a worktree belongs to: its repo's common .git folder's parent"""
    common = git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return str(Path(common).parent)


def info(wt, n):
    """What land and the cleanup need: the worktree, its checkout, the branch it lands in and its commits not there"""
    top = main_of(wt)
    into = base(top)
    branch = BRANCH.format(n=n)
    log = git(top, "log", "--format=%h %s", f"{into}..{branch}")
    return {"worktree": str(wt), "checkout": top, "branch": branch, "base": into,
            "commits": log.splitlines() if log else []}


def find(n, folder=""):
    """Task n's worktree: the one of folder's repo when folder is given, else the only one with its number"""
    if folder and toplevel(folder):
        wt = path_for(folder, n)[1]
        return wt if (wt / ".git").exists() else None
    found = sorted(ROOT.glob(f"*-{n}")) if ROOT.is_dir() else []
    return found[0] if len(found) == 1 else None


def repo_of(wt):
    """The repo a task's worktree is of, as its folder names it: nightdrive-companion of nightdrive-companion-4198"""
    return Path(wt).name.rsplit("-", 1)[0]


def of_repo(n, repo):
    """Task n's worktree of the repo named so (#4212: a task may have one in several), None when it has none there"""
    if not repo or "/" in repo or repo.startswith("."):
        raise ValueError(f"{repo!r} isn't a repo's name.")
    wt = ROOT / f"{repo}-{n}"
    return wt if (wt / ".git").exists() else None


def land(wt, n):
    """Task n's branch into its checkout's branch: rebased onto it (merges kept), then fast-forwarded there, never
    pushed. Stops with what to do when the worktree has uncommitted changes, a rebase stops on a conflict (Conflict,
    left in progress for the run to resolve), or the checkout's own uncommitted changes are in the way."""
    i = info(wt, n)
    if os.path.isdir(git(wt, "rev-parse", "--path-format=absolute", "--git-path", "rebase-merge")):
        raise ValueError(f"A rebase is in progress in {wt}: resolve it (git rebase --continue) or abort it first.")
    if git(wt, "status", "--porcelain"):
        raise ValueError(f"{wt} has uncommitted changes: commit them to {i['branch']} first (or drop them).")
    if not i["commits"]:
        return dict(i, landed=False, reason=f"{i['branch']} has nothing that {i['base']} doesn't have.")
    # The branch's tip before the rebase, so the old hashes can be told their new ones (rewritten()). Kept on disk
    # until it lands: after a conflict the run finishes the rebase by hand and lands again, by then on new hashes only.
    kept = Path(git(wt, "rev-parse", "--path-format=absolute", "--git-path", LAND_FROM))
    old_tip = kept.read_text().strip() if kept.is_file() else git(wt, "rev-parse", i["branch"])
    kept.write_text(old_tip + "\n")
    p = git(wt, "rebase", "--rebase-merges", i["base"], check=False)
    if p.returncode:
        files = git(wt, "diff", "--name-only", "--diff-filter=U").splitlines()
        if not files:   # it stopped for another reason: leave nothing half done
            git(wt, "rebase", "--abort", check=False)
            raise ValueError((p.stderr or p.stdout).strip())
        raise Conflict(f"Rebasing {i['branch']} onto {i['base']} stopped on a conflict in: {', '.join(files)}. "
                       f"Resolve them in {wt}, `git add` them and `git rebase --continue`, then land again "
                       f"(or `git rebase --abort`). Ask the user when the right resolution isn't clear.")
    before = git(i["checkout"], "rev-parse", "HEAD")
    p = git(i["checkout"], "merge", "--ff-only", i["branch"], check=False)
    if p.returncode:
        raise ValueError(f"{i['checkout']} didn't take {i['branch']}: " + (p.stderr or p.stdout).strip())
    kept.unlink(missing_ok=True)
    # The rebase gave the commits new hashes: these are the ones now in the checkout
    log = git(i["checkout"], "log", "--format=%h %s", f"{before}..HEAD")
    full = git(i["checkout"], "rev-parse", "HEAD")
    # before and full: what `tasks unland` reverts (landing.py, #3921)
    return dict(i, landed=True, commits=log.splitlines(), head=full[:9], before=before, full=full,
                rewritten=rewritten(i["checkout"], old_tip, before, full),
                # Git's rewrite of a changed hyprland.lua can leave Hyprland on its old config (#4166)
                hypr_reloaded=hypr_reload.after(i["checkout"], before, full))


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


def landed(wt, n):
    """Its branch has nothing its checkout's branch lacks"""
    try:
        return not info(wt, n)["commits"]
    except ValueError:
        return False


def remove(wt, n):
    """The worktree and its branch, once landed. A worktree with changes of its own (git refuses) stays: it says so.
    Returns "" when removed, else why not."""
    if not landed(wt, n):
        return f"{BRANCH.format(n=n)} hasn't landed: kept."
    top = main_of(wt)
    sandbox_down(wt)
    p = git(top, "worktree", "remove", str(wt), check=False)
    if p.returncode:
        return (p.stderr or p.stdout).strip()
    git(top, "branch", "-d", BRANCH.format(n=n), check=False)
    return ""


def sandbox_down(wt):
    """Its sandbox (Try's, #3914) goes with it: `down` removes only this checkout's container, and does nothing when
    there is none. A repo without Nightdrive's sandbox has nothing to take down."""
    nd = Path(wt) / "bin/nightdrive"
    if not (Path(wt) / "config/sandbox/sandbox").exists() or not os.access(nd, os.X_OK):
        return
    try:
        subprocess.run([str(nd), "sandbox", "down"], capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass    # the worktree goes anyway: `nightdrive sandbox list` marks a container whose checkout is gone


def every():
    """The worktrees in ROOT: [(path, number)]"""
    out = []
    for wt in sorted(ROOT.glob("*-*")) if ROOT.is_dir() else []:
        n = wt.name.rsplit("-", 1)[1]
        if n.isdigit() and (wt / ".git").exists():
            out.append((wt, int(n)))
    return out


def common_of(wt):
    """The repo's checkout a worktree belongs to, read from its .git file (`gitdir: <repo>/.git/worktrees/<name>`)
    without a git call; main_of's git when the file reads otherwise"""
    try:
        line = (Path(wt) / ".git").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    gitdir = Path(line.split(":", 1)[1].strip()) if line.startswith("gitdir:") else None
    if gitdir and gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
        return str(gitdir.parent.parent.parent)
    try:
        return main_of(wt)
    except ValueError:
        return ""


def waiting():
    """{number: [(commits, base, at, worktree)]}: each worktree's branch with commits its checkout's branch lacks,
    waiting to land (#4066: Needs you's Land), one per repo the task has a worktree in (#4212); at, its last commit's
    time (s), for when it began to wait (#4083: Needs you's order).
    Two git calls per repo, not one per task, as `tasks list --json` reads it on every change: the checkout's branch,
    and every task branch's ahead count (for-each-ref's ahead-behind, git 2.41)."""
    repos = {}
    for wt, n in every():
        top = common_of(wt)
        if top:
            repos.setdefault(top, {})[n] = wt
    out = {}
    for top, numbers in repos.items():
        into = git(top, "symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
        if not into:
            continue
        p = git(top, "for-each-ref", f"--format=%(refname:short) %(ahead-behind:{into}) %(committerdate:unix)",
                "refs/heads/task/", check=False)
        for line in p.stdout.splitlines() if p.returncode == 0 else []:
            parts = line.split()
            n = parts[0].rsplit("/", 1)[1] if len(parts) == 4 else ""
            if n.isdigit() and int(n) in numbers and parts[1].isdigit() and int(parts[1]) > 0:
                out.setdefault(int(n), []).append(
                    (int(parts[1]), into, int(parts[3]) if parts[3].isdigit() else 0, numbers[int(n)]))
    return out
