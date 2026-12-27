"""What the desktop stands on: room on the disks, the update channel's checkout, the desktop's list of
plugins, Nightdrive's packages."""
import os
import shutil
import time

from found import HOME, Finding, Skip, live, nightdrive, run, short, some

GB = 1024 ** 3
# (free bytes: broken soon, free bytes: worth a word). A new kernel takes some 200 MB of /boot
ROOM = {"/boot": (0.15 * GB, 0.4 * GB)}
ROOM_ELSE = (2 * GB, 10 * GB)
CHECKED = 3 * 24 * 3600     # the update check runs every 6 h: this long without one, it doesn't work
CACHE = os.path.join(HOME, ".cache/nightdrive")
BRANCHES = {"main": "stable", "dev": "dev"}


def size(n):
    return f"{n / GB:.1f} GB" if n >= GB else f"{n / 1024 ** 2:.0f} MB"


def disks(places=("/", HOME, "/boot")):
    found, seen, told = [], set(), []
    for path in places:
        try:
            u = shutil.disk_usage(path)
        except OSError:
            continue
        if (u.total, u.used) in seen:       # / and /home on one disk: btrfs gives its volumes the same numbers
            continue
        seen.add((u.total, u.used))
        name = "home" if path == HOME else path
        told.append(f"{size(u.free)} free on {name}")
        low, little = ROOM.get(path, ROOM_ELSE)
        if u.free >= little:
            continue
        level = "error" if u.free < low else "warning"
        title = f"{'Almost no' if level == 'error' else 'Little'} room left on {name}: {size(u.free)} of {size(u.total)}"
        if path == "/boot" and u.total < 10 * GB:
            found.append(Finding(level, title, "The next kernel may not fit.",
                                 "Remove a kernel you no longer start (sudo dnf remove and its name below). The installed "
                                 "ones, and the one that runs now is uname -r's:", "rpm -qf /lib/modules/*/vmlinuz"))
        else:
            app = os.path.exists(os.path.join(HOME, ".local/bin/disk-usage"))
            found.append(Finding(level, title, "Updates, syncs and saving stop when it is full.", "See what takes it:",
                                 "disk-usage" if app else f"du -xh --max-depth=2 {short(path)} | sort -h | tail -30"))
    return found, ", ".join(told)


def channel():
    repo = live()
    git = lambda *a: run(["git", "-C", repo, *a])     # noqa: E731
    head = git("rev-parse", "--git-dir")
    if not head or head[0] != 0:
        raise Skip(f"{short(repo)} isn't a git checkout")
    where = os.path.join(repo, head[1].strip())
    branch = git("branch", "--show-current")[1].strip()
    found, here = [], short(repo)
    for name, what in (("rebase-merge", "rebase"), ("rebase-apply", "rebase"), ("MERGE_HEAD", "merge")):
        if os.path.exists(os.path.join(where, name)):
            found.append(Finding("error", f"A {what} was left unfinished in {here}", "The desktop runs what is there now.",
                                 "See where it stopped, then go on or give it up "
                                 f"(git -C {here} {what} --continue, or --abort):", f"git -C {here} status"))
            break
    if branch not in BRANCHES and not found:
        found.append(Finding("warning", f"Not on an update channel: {'branch ' + branch if branch else 'no branch'}",
                             "Updates follow stable or dev.", "Go back to one (or channel dev):", "nightdrive channel stable"))
    if branch in BRANCHES:
        dirty = git("status", "--porcelain", "--untracked-files=no")
        ahead = git("rev-list", "--count", f"origin/{branch}..HEAD")
        why = []
        if dirty and dirty[1].strip():
            why.append("uncommitted changes")
        if ahead and ahead[0] == 0 and ahead[1].strip() not in ("", "0"):
            why.append(f"{ahead[1].strip()} commit{"s" * (ahead[1].strip() != "1")} that aren't on origin")
        if why:
            found.append(Finding("note", f"{here} has {' and '.join(why)}", "nightdrive update never pulls over your own "
                                 "work: Nightdrive itself stays as it is, the rest updates.",
                                 "Nothing to do if the work is yours. To see it:", f"git -C {here} status"))
    try:
        checked = os.path.getmtime(os.path.join(CACHE, "updates"))
    except OSError:
        checked = 0
    if time.time() - checked > CHECKED:
        found.append(Finding("warning", "Nightdrive hasn't looked for updates for days" if checked else
                             "Nightdrive hasn't looked for updates yet", "It should every 6 hours.", "Look now:",
                             "nightdrive update check"))
    return found, f"{BRANCHES.get(branch, 'custom')} (branch {branch or 'none'})"


def plugins():
    out = run([nightdrive(), "plugins", "list"], timeout=60)
    rows = [line.split("\t") for line in out[1].splitlines()] if out and out[0] == 0 else []
    rows = [r for r in rows if len(r) >= 11]
    if not rows:
        return [Finding("error", "The plugins can't be read", (out[2].strip()[-300:] if out else ""), "See what it says:",
                        "nightdrive plugins")], ""
    on = [r for r in rows if r[6] == "1" and r[9] == "0"]
    found = []
    # The list the desktop reads (Plugins.qml, bindings.lua): an app removed or installed by hand leaves it old
    try:
        with open(os.path.join(CACHE, "plugins"), encoding="utf-8") as f:
            shown = set(f.read().split())
    except OSError:
        shown = set()
    differ = sorted(shown ^ {r[0] for r in on})
    if differ:
        cmd = [nightdrive(), "plugins", "installed"]
        found.append(Finding("warning", "The desktop's list of plugins is out of date", some(differ),
                             "Write it again:", "nightdrive plugins installed", cmd))
    return found, f"{len(on)} on"


def packages():
    """Nightdrive's own packages, the list `nightdrive update` installs from (update.sh › New packages). A plugin's
    packages= isn't one to check: it names every architecture's."""
    repo = live()
    machine = run([os.path.join(repo, "config/hypr/scripts/platform"), "machine"])
    lists = ["packages.txt", "packages-hyprland.txt"] + ([f"packages-{machine[1].strip()}.txt"] if machine else [])
    lists = [p for p in (os.path.join(repo, name) for name in lists) if os.path.exists(p)]
    out = run([os.path.join(repo, "config/system/packages"), *lists])
    want = sorted({p for p in out[1].split() if p[0].isalnum()}) if out else []     # not a group (@…), nor an option
    has = run(["rpm", "-q", "--whatprovides", "--qf", "", "--", *want]) if want else None
    if has is None:
        raise Skip("no package list or no rpm here")
    lines = set((has[1] + has[2]).splitlines())
    lost = [p for p in want if f"no package provides {p}" in lines]
    if lost:    # one Fedora hasn't got for this architecture (microcode_ctl is x86's) is left out by the update too
        known = run(["dnf", "-q", "-C", "repoquery", "--qf", "%{name}\n", "--", *lost])
        if known and known[0] == 0:     # with no metadata cached yet, all of them are told
            lost = [p for p in lost if p in known[1].split()]
    if not lost:
        return [], "all installed"
    return [Finding("warning", f"{len(lost)} of Nightdrive's packages {'is' if len(lost) == 1 else 'are'} missing",
                    some(lost, 12), "Install them:", "nightdrive update")], ""
