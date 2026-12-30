"""nightdrive verify's app load: each app the change touches is started offscreen, and a QML load error is a finding (#4904).

A syntax error in plugins/deck/app/Rows.qml (a bare `||`) passed verify, as the sandbox loads the desktop's shell and
not the apps' windows, and the Deck window failed to load (#4797). `qs -p plugins/<app>/app/shell.qml` with
QT_QPA_PLATFORM=offscreen shows it at once ("Failed to load configuration … caused by @Rows.qml[12:5]: …"), with no
window anywhere and in a throwaway home.

An app is loaded when a changed QML or JS file is in its tree, the files its links reach included (kit/ and the shared
components link to config/quickshell), so a change to the kit loads every app that uses it and an untouched app isn't
started at all.
"""
import concurrent.futures
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time

APPS_DIR = "plugins"            # plugins/<id>/app/shell.qml
QML_SUFFIXES = (".qml", ".js", ".mjs")
LOAD_TIMEOUT = 30                # seconds for "Configuration Loaded": a cold start of a big app takes a few
ANSI = re.compile(r"\x1b\[[0-9;]*m")
# "@Covers.qml[10:14]: Expected token `;'": the file is relative to the app's folder
WHERE = re.compile(r"@([^\s\[]+)\[(\d+):(\d+)\]")


def apps(root):
    """Every app's folder, repo-relative: plugins/deck/app."""
    base = os.path.join(root, APPS_DIR)
    if not os.path.isdir(base):
        return []
    return sorted(f"{APPS_DIR}/{p}/app" for p in os.listdir(base)
                  if os.path.isfile(os.path.join(base, p, "app", "shell.qml")))


def reach(root, app):
    """(files, folders) the app's tree reaches, links followed, as repo-relative real paths."""
    real_root = os.path.realpath(root)
    files, dirs, seen = set(), set(), set()
    for d, subdirs, names in os.walk(os.path.join(root, app), followlinks=True):
        rd = os.path.realpath(d)
        if rd in seen:            # a link back up the tree
            subdirs[:] = []
            continue
        seen.add(rd)
        dirs.add(os.path.relpath(rd, real_root))
        for n in names:
            files.add(os.path.relpath(os.path.realpath(os.path.join(d, n)), real_root))
    return files, dirs


def touched(root, files, deleted=()):
    """The apps a change touches: a changed QML/JS file (or qmldir) in their tree, or one deleted from a folder in it."""
    def qml(f):
        return f.endswith(QML_SUFFIXES) or os.path.basename(f) == "qmldir"
    files = [f for f in files if qml(f)]
    deleted = [f for f in deleted if qml(f)]
    if not files and not deleted:
        return []
    real_root = os.path.realpath(root)
    # a changed file named by its real path, in case it is reached through a link of its own
    files = {os.path.relpath(os.path.realpath(os.path.join(root, f)), real_root) for f in files}
    out = []
    for app in apps(root):
        reached, dirs = reach(root, app)
        # a shared component is linked file by file (Theme.qml): its dangling link is still in reached
        if files & reached or any(f in reached or os.path.dirname(f) in dirs for f in deleted):
            out.append(app)
    return out


def deleted_files(root, base):
    """Files gone since base, committed or not: a QML file an app still uses breaks its load as surely as a typo. A moved
    one counts as gone from its old place (--no-renames), where the links still point."""
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "--diff-filter=D", base, "--"], cwd=root, capture_output=True,
                       text=True)
    return [f for f in r.stdout.split("\n") if f]


def environment(home, isolated):
    env = isolated(home)
    env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
    # the user's own commands (deck, tasks, nightdrive: ~/.local/bin, the live checkout's bin) stay out of reach, so
    # the app finds none, as in a new home: only what is installed for the system stays on PATH
    home = os.path.realpath(os.path.expanduser("~")) + os.sep
    env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep)
                                  if p and not os.path.realpath(p).startswith(home))
    return env


def stop(proc):
    """The app and what it started (its own session), not the user's app of the same path (they share a path)."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(3)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait()


def where(root, app, text):
    """'@Covers.qml[10:14]' as 'plugins/deck/app/Covers.qml:10:14', its real path when reached through a link."""
    def repl(m):
        path = os.path.join(root, app, m.group(1))
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root)) if os.path.exists(path) else \
            os.path.join(app, m.group(1))
        return f"{rel}:{m.group(2)}:{m.group(3)}"
    return WHERE.sub(repl, text)


def offscreen(root, app, isolated, guarded=lambda home: [], timeout=LOAD_TIMEOUT):
    """(qs's output, loaded, still running at the timeout, exit code) of one app started offscreen.
    guarded: the start of its command, which keeps the user's disks out of its reach (.github/ci/guard.py)."""
    with tempfile.TemporaryDirectory(prefix="verify-app-") as home:
        log = os.path.join(home, "qs.log")
        with open(log, "w+", encoding="utf-8", errors="replace") as out:
            proc = subprocess.Popen([*guarded(home), "qs", "--no-color", "-p", os.path.join(root, app, "shell.qml")], cwd=root,
                                    env=environment(home, isolated), stdout=out, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
            end, loaded = time.monotonic() + timeout, False
            while time.monotonic() < end:
                out.seek(0)
                if "Configuration Loaded" in out.read():
                    loaded = True
                    break
                if proc.poll() is not None:
                    break
                time.sleep(0.1)
            hung = not loaded and proc.poll() is None
            stop(proc)
            out.seek(0)
            return out.read(), loaded, hung, proc.returncode


# Inside the sandbox (its repo is this checkout, read-only, at /home/nd/nightdrive): the same start and wait, in a
# throwaway home, its window on the sandbox's own Hyprland, drawn without the GPU: six at once would take more of its queues
# than are kept for a sandbox's apps (gpu_queues.py, #6370). $1 the app's folder, $2 the tenths of a second to wait.
SANDBOX_SCRIPT = r"""h=$(mktemp -d); cd /home/nd/nightdrive || exit 9
HOME=$h LIBGL_ALWAYS_SOFTWARE=1 setsid qs --no-color -p "$1/shell.qml" >"$h/qs.log" 2>&1 &
pid=$!; i=0; state=exited
while [ "$i" -lt "$2" ]; do
  grep -q "Configuration Loaded" "$h/qs.log" && { state=loaded; break; }
  kill -0 "$pid" 2>/dev/null || break
  sleep 0.1; i=$((i+1))
done
[ "$state" = exited ] && kill -0 "$pid" 2>/dev/null && state=hung
kill -TERM -- "-$pid" 2>/dev/null; sleep 0.3; kill -KILL -- "-$pid" 2>/dev/null
cat "$h/qs.log"; echo "verify-app: $state"; rm -rf "$h"
"""


def in_sandbox(root, app, name, timeout=LOAD_TIMEOUT):
    """The same as offscreen(), in the checkout's sandbox: a layer-shell window (PanelWindow) needs a compositor."""
    cmd = [os.path.join(root, "config/sandbox/sandbox"), *(["--name", name] if name else []), "exec", "sh", "-c",
           SANDBOX_SCRIPT, "sh", app, str(timeout * 10)]
    r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    text = r.stdout + r.stderr
    state = re.findall(r"^verify-app: (\w+)$", text, re.M)
    if not state:   # the sandbox didn't start, or exec failed
        return text, False, False, r.returncode
    return text, state[-1] == "loaded", state[-1] == "hung", None


def verdict(root, app, text, loaded, hung, rc, timeout=LOAD_TIMEOUT):
    """Problem lines from one load: none once qs said the configuration loaded."""
    if loaded:
        return []
    text = ANSI.sub("", text)
    errors = [re.sub(r"^ERROR:?\s*", "", line.strip()) for line in text.splitlines() if line.lstrip().startswith("ERROR")]
    if not errors:
        tail = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("verify-app:")][-5:]
        head = f"didn't load in {timeout} s" if hung else f"qs exited ({rc})" if rc is not None else "qs exited"
        return [f"app {app}: {head}", *("  " + line for line in tail)]
    # the deepest cause names the file and line; the rest say which component it broke
    return [f"app {app}: {where(root, app, errors[-1].removeprefix('caused by '))}",
            *("  " + where(root, app, e) for e in errors[:-1])]


def needs_compositor(text):
    """Offscreen has no layer shell: an app with a PanelWindow (Files' Quick Look, the kit's image preview) stops there
    before the rest of it is read, so only a compositor tells whether it loads."""
    return "No PanelWindow backend loaded" in text


def check(root, base, files, isolated, sandbox=True, name=None, guarded=lambda home: []):
    """(problems, the apps loaded, the apps left unloaded and why): every touched app, loaded side by side offscreen,
    and in the sandbox those that need a compositor (unless sandbox is False)."""
    todo = touched(root, files, deleted_files(root, base) if base else [])
    if not todo:
        return [], [], []
    if not shutil.which("qs"):
        return [], [], [(a, "qs is not installed") for a in todo]
    with concurrent.futures.ThreadPoolExecutor(min(6, len(todo))) as pool:
        results = dict(zip(todo, pool.map(lambda a: offscreen(root, a, isolated, guarded), todo)))
        later = [a for a, r in results.items() if not r[1] and needs_compositor(r[0])]
        if sandbox and later:
            results.update(zip(later, pool.map(lambda a: in_sandbox(root, a, name), later)))
    skipped = [] if sandbox else [(a, "it needs the sandbox (a PanelWindow)") for a in later]
    done = [a for a in todo if a not in dict(skipped)]
    return [line for a in done for line in verdict(root, a, *results[a])], done, skipped
