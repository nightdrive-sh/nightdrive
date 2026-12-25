"""Which program a process is, for the turns on the GPU (gpu_turn.py) and their log (gpu_history.py, #5983), and which
programs have the GPU open at all, in a turn or not."""
import os
import time

SHOWN = 90      # characters of a command


def stat(pid):
    """/proc/PID/stat's fields after the name (the state is 0, the parent 1, the start 19), or []."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            return f.read().rpartition(b")")[2].split()
    except OSError:
        return []


def parent(pid):
    fields = stat(pid)
    return int(fields[1]) if len(fields) > 1 else 0


def began(pid):
    """When it started, in the kernel's ticks since the boot: with the pid, it is that process and no later one. 0: gone."""
    fields = stat(pid)
    return int(fields[19]) if len(fields) > 19 and fields[0] not in (b"Z", b"X") else 0


def ancestors(pid):
    while (pid := parent(pid)) > 1:
        yield pid


def about(pid):
    """{pid, what, task, folder, since}: "TESTWIN-41: qs -p app", 5967, dotfiles-5967, a Unix time; without those that
    can't be told."""
    def read(name):
        try:
            with open(f"/proc/{pid}/{name}", "rb") as f:
                return f.read().decode(errors="replace").split("\0")
        except OSError:
            return []
    argv = [a for a in read("cmdline") if a] or ["?"]
    env = dict(v.partition("=")[::2] for v in read("environ"))
    names = [os.path.basename(a) for a in argv]
    if "testwin_proc.py" in names:
        head, argv = env.get("NIGHTDRIVE_TESTWIN", "testwin") + ": ", argv[names.index("testwin_proc.py") + 1:]
    elif "testwin" in names[:4] and "--" in argv:
        head, argv = "testwin: ", argv[argv.index("--") + 1:]
    elif "gpu_turn.py" in names and "--" in argv:
        head, argv = "", argv[argv.index("--") + 1:]
    elif names[0] == "flock":
        head, argv = "", argv[2:]
    else:
        head, argv = "", argv[1:] if names[0].startswith("python") and len(argv) > 1 else argv
        argv = [a for a in argv if a != "-I"]
    text = head + " ".join(argv).replace(os.path.expanduser("~"), "~")
    out = {"pid": int(pid), "what": text[:SHOWN] + ("…" if len(text) > SHOWN else "")}
    if env.get("NIGHTDRIVE_TASK", "").isdigit():
        out["task"] = int(env["NIGHTDRIVE_TASK"])
    try:
        out["folder"] = os.path.basename(os.readlink(f"/proc/{pid}/cwd"))
        out["since"] = round(os.stat(f"/proc/{pid}").st_mtime)
    except OSError:
        pass
    return out


def told(a, age=False):
    """about()'s in a few words: "TESTWIN-41: qs -p app (pid 42, #5967, dotfiles-5967, 3 min)", the last with age."""
    more = [f"pid {a['pid']}"] + ([f"#{a['task']}"] if a.get("task") else []) + ([a["folder"]] if a.get("folder") else [])
    if age and a.get("since"):
        more.append(f"{round((time.time() - a['since']) / 60)} min")
    return f"{a['what']} ({', '.join(more)})"


def words(pid):
    return told(about(pid), age=True)


def gpu_files(pid):
    """The DRM clients of the /dev/dri files pid has open: a client is one opening of the file, passed on to whatever
    the program starts. "" for one without a number (a driver that gives none)."""
    out = set()
    for fd in os.listdir(f"/proc/{pid}/fd"):
        try:
            if not os.readlink(f"/proc/{pid}/fd/{fd}").startswith("/dev/dri/"):
                continue
            with open(f"/proc/{pid}/fdinfo/{fd}", encoding="utf-8") as f:
                out.add(next((x.split()[1] for x in f if x.startswith("drm-client-id:")), ""))
        except (OSError, IndexError):
            continue        # closed meanwhile
    return out


def gpu_users():
    """({pid: clients} of the programs that have the GPU open, [pid] that only got another's open file from it, how many
    of this user's processes don't let their files be seen). Whether they draw just now isn't told: asahi's fdinfo has
    the client's number alone, no time on the GPU."""
    clients, unseen = {}, 0
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            if found := gpu_files(d):
                clients[int(d)] = found
        except PermissionError:
            try:
                unseen += os.stat(f"/proc/{d}").st_uid == os.getuid()
            except OSError:
                pass
        except OSError:
            pass
    # The one that opened it started before those it gave it to
    owner = {}
    for pid in sorted(clients, key=began):
        for c in clients[pid]:
            owner.setdefault(c, pid)
    own = {p: sorted(c for c in clients[p] if not c or owner[c] == p) for p in clients}
    return {p: c for p, c in own.items() if c}, sorted(p for p, c in own.items() if not c), unseen
