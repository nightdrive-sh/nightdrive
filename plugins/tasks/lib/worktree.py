#!/usr/bin/env python3
"""A task's run in a git worktree of its own (#3905, app/PLAN.md › Worktrees): git's side, nothing of Tasks' own.

Every run used to edit the project's one checkout (~/dotfiles), so a commit question showed other sessions' changes
and unfinished code reached the live desktop at once. Now a run of task N works in
~/.local/share/nightdrive/worktrees/<repo>-N on branch task/N, made from the branch the project's checkout has out
(dev here, main in Deck or Ferry, calendar in ~/dotfiles-calendar). The run commits there without asking; landing it
is the user's yes: rebased onto that branch and fast-forwarded into that checkout, never pushed. Both are kept when
the worktree is made (target()): a checkout that has another branch out by then refuses it. Once the task is done and its branch landed, the
worktree and the branch go.

The worktree's folder keeps the repo's name before the number, so the sandbox, which names itself after a folder
without its `dotfiles-` prefix, runs one called N for it.
"""

import os
import subprocess
from pathlib import Path

ROOT = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nightdrive/worktrees"
BRANCH = "task/{n}"
LAND_FROM = "nightdrive-land-from"   # in the worktree's git folder: the branch's tip before a rebase that stopped
# Also there: the checkout it was made from and that checkout's branch then, one a line (#4696). Told again at land
# time, the target followed whatever the checkout had out by then (main after `nightdrive channel stable`, which took
# dev's unreleased commits along), and the common .git folder's parent was the wrong checkout for a project that is
# itself a worktree (~/dotfiles-calendar landed in ~/dotfiles' dev) or a submodule.
INTO = "nightdrive-land-into"
# Also there: `tasks unland`'s revert commits of the task's landings, one a line (#4697). The landed commits stay in
# the checkout's branch's history, so the branch looked landed, and Land's rebase took the reverted work out of the
# worktree too: land (lander.py) undoes them first, and until it has, they wait to land.
TAKEN_BACK = "nightdrive-taken-back"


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
        made = created_from(top, branch) or base(top)   # a resumed branch keeps the one it was made from
    else:
        made = base(top)
        git(top, "worktree", "add", "-b", branch, str(wt), made)
    keep_target(wt, top, made)
    return str(inner)


def main_of(wt):
    """The repo's main checkout: its common .git folder's parent. Not where a task lands (target())"""
    common = git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return str(Path(common).parent)


def git_dir(wt):
    """The worktree's own git folder (<repo>/.git/worktrees/<name>), read from its .git file without a git call;
    git's when wt is a folder inside it. The file's path is relative to wt with worktree.useRelativePaths (git 2.48)"""
    try:
        line = (Path(wt) / ".git").read_text(encoding="utf-8").strip()
        if line.startswith("gitdir:"):
            return (Path(wt) / line.split(":", 1)[1].strip()).resolve()
    except OSError:
        pass
    return Path(git(wt, "rev-parse", "--absolute-git-dir"))


def keep_target(wt, top, branch):
    (git_dir(wt) / INTO).write_text(f"{os.path.realpath(top)}\n{branch}\n", encoding="utf-8")


def target(wt, n=None):
    """(checkout, branch): where task n's worktree lands, as ensure() kept them when it made it (#4696). One made
    before that has them told by its branch's reflog ("branch: Created from dev") and the checkout that has that
    branch out, and kept; without a reflog, the repo's only checkout. Anything less certain stops: landing in the
    wrong branch takes its unreleased commits along."""
    try:
        top, into = (git_dir(wt) / INTO).read_text(encoding="utf-8").splitlines()[:2]
        if top and into:
            return top, into
    except (OSError, ValueError):
        pass
    n = int(Path(wt).name.rsplit("-", 1)[1]) if n is None else n
    made = created_from(wt, BRANCH.format(n=n))
    outs = checkouts(wt)
    if made:
        hits = [top for top, out in outs if out == made]
        if hits:
            try:
                keep_target(wt, hits[0], made)
            except OSError:
                pass    # told again next time
            return hits[0], made
        if len(outs) == 1:
            raise ValueError(wrong_branch(outs[0][0], outs[0][1], made, n))
        raise ValueError(f"No checkout has {made} out, and #{n} was made from it: switch one back to {made} first.")
    if len(outs) == 1 and outs[0][1]:
        return outs[0]
    raise ValueError(f"Can't tell which checkout #{n} lands in: its branch doesn't say where it was made from, and "
                     f"the repo has {len(outs)} checkouts. Land it by hand (git rebase, git merge --ff-only).")


def created_from(where, branch):
    """The branch git made branch from, as its reflog's first line says it, "" when it doesn't (no reflog, or made
    from a commit)"""
    p = git(where, "reflog", "show", "--format=%gs", f"refs/heads/{branch}", "--", check=False)
    lines = p.stdout.strip().splitlines() if p.returncode == 0 else []
    said = lines[-1] if lines else ""
    made = said[len("branch: Created from "):].strip() if said.startswith("branch: Created from ") else ""
    return "" if made == "HEAD" or made.startswith("refs/") or " " in made else made


def checkouts(where):
    """[(path, branch or "")]: the repo's checkouts that aren't a task's worktree, real paths. One on a task/ branch
    is a task's too, made by hand elsewhere (~/Projects/nightdrive-companion-4214)"""
    out, path = [], None
    for line in git(where, "worktree", "list", "--porcelain").splitlines() + [""]:
        if line.startswith("worktree "):
            path, branch = line[9:], ""
        elif line.startswith("branch refs/heads/"):
            branch = line[18:]
        elif not line and path:
            if not ours(path) and not branch.startswith("task/") and os.path.isdir(path):
                # A submodule's is listed as its git folder (<super>/.git/modules/<sub>): git knows its files' place
                top = path if (Path(path) / ".git").exists() else toplevel(path) or path
                out.append((os.path.realpath(top), branch))
            path = None
    return out


def wrong_branch(top, out, into, n):
    return (f"{Path(top).name} has {out or 'no branch'} out, #{n} was made from {into}: "
            f"switch it back to {into} to land it.")


def check_out(i, n):
    """The checkout still has the branch the task was made from out: a merge there goes into whatever it has"""
    if not os.path.isdir(i["checkout"]):
        raise ValueError(f"{i['checkout']}, which #{n} was made from, isn't there anymore.")
    out = git(i["checkout"], "symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    if out != i["base"]:
        raise ValueError(wrong_branch(i["checkout"], out, i["base"], n))


def info(wt, n):
    """What land and the cleanup need: the worktree, its checkout, the branch it lands in and its commits not there,
    unland's reverts it undoes first (taken_back, a line each in commits) and why its HEAD isn't the branch
    (off_branch, "" when it is). Read in the worktree: the branches are the repo's, wherever its checkout is"""
    top, into = target(wt, n)
    branch = BRANCH.format(n=n)
    log = git(wt, "log", "--format=%h %s", f"{into}..{branch}")
    back = taken_back(wt, into, branch)
    again = [f"{r[:9]} Reland #{n}: undo {git(wt, 'log', '-1', '--format=%s', r)}" for r in back]
    return {"worktree": str(wt), "checkout": top, "branch": branch, "base": into,
            "commits": again + (log.splitlines() if log else []), "taken_back": back,
            "off_branch": off_branch(wt, branch, into)}


def off_branch(wt, branch, into):
    """Why the worktree's HEAD isn't the task's branch, naming its commits that neither branch has; "" when it is
    (#4697). A run that switched away (git switch --detach, another branch) commits there: land would rebase that and
    land the branch without them, and removing the worktree would leave them to git's gc."""
    out = git(wt, "symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    if out == branch:
        # Back on it, the detached commits left behind are only in the worktree's reflog, which Done removes (#4843)
        from strays import strays   # it imports this module
        lost = strays(wt, branch, into)
        if not lost:
            return ""
        return (f"{wt} has commits made on a detached HEAD that no branch has, which removing it would lose: "
                + "; ".join(lost[:5]) + (f" and {len(lost) - 5} more" if len(lost) > 5 else "")
                + f". Bring them to {branch} (git cherry-pick), or keep them on a branch of their own "
                f"(git branch NAME HASH) if they aren't wanted, first.")
    p = git(wt, "log", "--format=%h %s", "HEAD", "--not", into, branch, check=False)
    mine = p.stdout.splitlines() if p.returncode == 0 else []
    has = f"{out} out" if out else "a detached HEAD"
    return (f"{wt} has {has}, not {branch}" + (f", with commits {branch} doesn't have: " + "; ".join(mine[:5])
            + (f" and {len(mine) - 5} more" if len(mine) > 5 else "") if mine else "")
            + f". Switch back (git switch {branch}) and bring them along (git merge or cherry-pick) first.")


def keep_taken_back(wt, shas):
    """unland's revert commits of the task's landings, for its worktree's next land"""
    f = git_dir(wt) / TAKEN_BACK
    old = f.read_text(encoding="utf-8").split() if f.is_file() else []
    f.write_text("".join(s + "\n" for s in old + list(shas)), encoding="utf-8")


def forget_taken_back(wt):
    (git_dir(wt) / TAKEN_BACK).unlink(missing_ok=True)


def taken_back(wt, into, branch):
    """unland's reverts kept for the worktree that are in into and that its branch hasn't undone yet, in the order
    made. Undone: a commit of the branch not in into names its full hash (a Reland's, or `git revert`'s "This reverts
    commit"). Not by the branch having the revert: a run that merged into after the unland has it, and has lost the
    work from its files as well"""
    try:
        shas = (git_dir(wt) / TAKEN_BACK).read_text(encoding="utf-8").split()
    except OSError:
        return []
    def kept(s):
        if git(wt, "merge-base", "--is-ancestor", s, into, check=False).returncode:
            return False
        p = git(wt, "log", "-1", "--format=%h", "--fixed-strings", f"--grep={s}", f"{into}..{branch}", check=False)
        return p.returncode == 0 and not p.stdout.strip()
    return [s for s in shas if kept(s)]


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


def landed(wt, n):
    """Its branch has nothing its checkout's branch lacks (nor work taken back to land again), and its HEAD is it"""
    try:
        i = info(wt, n)
    except ValueError:
        return False
    return not i["commits"] and not i["off_branch"]


def remove(wt, n):
    """The worktree and its branch, once landed. A worktree with changes of its own (git refuses) or another HEAD
    out stays: it says so. Returns "" when removed, else why not."""
    try:
        i = info(wt, n)
    except ValueError:
        i = {"commits": [None], "off_branch": ""}
    if i["off_branch"]:
        return i["off_branch"] + " Kept."
    if i["commits"]:
        return f"{BRANCH.format(n=n)} hasn't landed: kept."
    top = target(wt, n)[0]
    top = top if os.path.isdir(top) else main_of(wt)   # its checkout gone: any of the repo's removes it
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


def waiting():
    """{number: [(commits, base, at, worktree)]}: each worktree's branch with commits the branch it was made from
    lacks, waiting to land (#4066: Needs you's Land), one per repo the task has a worktree in (#4212); at, its last
    commit's time (s), for when it began to wait (#4083: Needs you's order). Its base is kept (target()), not what the
    checkout has out now: a checkout switched away still shows the task waiting, and Land says what to do.
    One git call per checkout and branch, not one per task, as `tasks list --json` reads it on every change: every
    task branch's ahead count (for-each-ref's ahead-behind, git 2.41)."""
    groups = {}
    for wt, n in every():
        try:
            groups.setdefault(target(wt, n), {})[n] = wt
        except (OSError, ValueError):
            continue    # it can't tell where it lands: tasks show says why
    out = {}
    for (_, into), numbers in groups.items():
        where = next(iter(numbers.values()))   # a worktree: its checkout may be gone
        p = git(where, "for-each-ref", f"--format=%(refname:short) %(ahead-behind:{into}) %(committerdate:unix)",
                "refs/heads/task/", check=False)
        for line in p.stdout.splitlines() if p.returncode == 0 else []:
            parts = line.split()
            n = parts[0].rsplit("/", 1)[1] if len(parts) == 4 else ""
            if n.isdigit() and int(n) in numbers and parts[1].isdigit() and int(parts[1]) > 0:
                out.setdefault(int(n), []).append(
                    (int(parts[1]), into, int(parts[3]) if parts[3].isdigit() else 0, numbers[int(n)]))
        for n, wt in numbers.items():   # unland's work waits again (#4697); a file read for the others
            if not any(w == wt for *_, w in out.get(n, [])) and (git_dir(wt) / TAKEN_BACK).is_file():
                back = taken_back(wt, into, BRANCH.format(n=n))
                at = git(wt, "log", "-1", "--format=%ct", back[-1], check=False).stdout.strip() if back else ""
                if back:
                    out.setdefault(n, []).append((len(back), into, int(at) if at.isdigit() else 0, wt))
    return out
