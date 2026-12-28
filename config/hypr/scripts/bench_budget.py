"""nightdrive bench --budget: does an app's load cost more than it may? For CI and verify (#5925).

The times of bench's own table need a screen and an idle machine, which CI and a machine in use aren't. This loads the
app's QML offscreen and takes the processor time it used until Quickshell said it was loaded: another program's load
delays that but hardly adds to it. The machine's own speed goes by comparing it with the smallest app on the kit
(kit-example), loaded beside it: an app at 2.0 costs twice that. bench-budget.json has how much each may cost; a new
app without a line may cost DEFAULT.

What it can't see: the drawing, and what the app does once loaded (its data, its commands). Those are the table's.
"""
import concurrent.futures
import glob
import json
import os
import select
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
FILE = os.path.join(HERE, "bench-budget.json")
REFERENCE = "config/quickshell/kit-example"
DEFAULT = 3.0           # × the reference, for an app with no line of its own
ROUNDS = 2              # loads of each, in turns
AGAIN = 6               # more for one over its budget, added to what it has, before it is said to be
TIMES = 2               # how many times more: a real slowdown stays over, a chance one comes back under
MARGIN = 1.3            # --set-budget writes the measured cost times this
TIMEOUT = 60            # s for a load on a busy machine


def used(pid):
    """ms of processor time of all its threads so far (not its children's: a command it runs isn't its load)."""
    total = 0
    for path in glob.glob(f"/proc/{pid}/task/*/schedstat"):
        try:
            with open(path) as f:
                total += int(f.read().split()[0])
        except (OSError, IndexError, ValueError):       # a thread that has ended
            pass
    return total / 1e6


def load(folder, home):
    """ms of processor time until the config was loaded; RuntimeError with Quickshell's words when it wasn't."""
    env = {"HOME": home, "XDG_RUNTIME_DIR": home, "PATH": "/usr/local/bin:/usr/bin", "LANG": "C.UTF-8", "NO_COLOR": "1",
           "QT_QPA_PLATFORM": "offscreen", "QT_QPA_PLATFORMTHEME": "generic", "NIGHTDRIVE_TESTWIN": "TESTWIN-budget",
           "DBUS_SESSION_BUS_ADDRESS": f"unix:path={home}/no-bus"}
    # Chromium won't start as root with its own sandbox: the tests' runner says so in CI's container (#5998)
    env.update({k: os.environ[k] for k in ("QTWEBENGINE_DISABLE_SANDBOX",) if k in os.environ})
    proc = subprocess.Popen(["qs", "--no-color", "-p", folder], env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    said, end = b"", time.monotonic() + TIMEOUT
    try:
        while (left := end - time.monotonic()) > 0:
            if not select.select([proc.stdout], [], [], left)[0]:
                break
            got = os.read(proc.stdout.fileno(), 65536)
            if b"Configuration Loaded" in said + got:
                return used(proc.pid)
            if not got:
                break
            said += got
        raise RuntimeError(f"{folder}: not loaded: " + b" ".join(said.split()[-40:]).decode(errors="replace"))
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        proc.stdout.close()


def pairs(root, folder, rounds):
    """[(the reference's ms, the app's ms)] of so many loads of each, in turns."""
    kit = os.path.join(root, "config/quickshell/kit")
    if kit not in sys.path:
        sys.path.insert(0, kit)
    import appkeys      # its stand-ins for the layers offscreen can't have
    got = []
    with tempfile.TemporaryDirectory(prefix="nd-budget-") as tmp:
        for i in range(rounds):
            pair = []
            for what in (REFERENCE, folder):
                to = os.path.join(tmp, what.replace("/", "-"))
                if not i:
                    appkeys.mirror(root, what, to, appkeys.STAND_INS)
                home = tempfile.mkdtemp(dir=tmp)
                pair.append(load(os.path.join(to, what), home))
                shutil.rmtree(home, ignore_errors=True)
            got.append(tuple(pair))
    return got


def cost(got):
    """The app's cost: the median of its loads, each over the reference's load just before it, which the same machine
    ran as busy. The cheapest of each, taken before, was a matter of luck: a rare quick load of the reference alone
    made every app cost more, and Files, unchanged, came 2 % over in CI (#6053)."""
    return statistics.median(app / ref for ref, app in got)


def measure(root, folder, rounds=ROUNDS):
    return cost(pairs(root, folder, rounds))


def budgets():
    with open(FILE) as f:
        return json.load(f)


def over(root, name, folder, may=None, guarded=None):
    """None within the budget, else the finding's line. guarded: verify's, the start of a command that keeps the user's
    disks from the app (.github/ci/guard.py): the whole measuring goes in there, as it does in CI."""
    if guarded:
        with tempfile.TemporaryDirectory(prefix="nd-budget-") as home:
            r = subprocess.run([*guarded(home), sys.executable, "-I", os.path.realpath(__file__), root, name, folder],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.stdout.strip() or (f"{name}: its load couldn't be measured: {r.stderr.strip()[-300:]}" if r.returncode else None)
    may = (budgets() if may is None else may).get(name, DEFAULT)
    try:
        got = pairs(root, folder, ROUNDS)
        for _ in range(TIMES):
            if cost(got) <= may:
                break
            got += pairs(root, folder, AGAIN)
    except RuntimeError as e:       # a finding, not the end of the other apps' check
        layer = " (offscreen has no layers: a stand-in for it goes in STAND_INS, kit/appkeys.py)" if "PanelWindow" in str(e) else ""
        return f"{name}: its load couldn't be measured{layer}: {e}"
    if cost(got) <= may:
        return None
    each = " ".join(f"{app / ref:.2f}" for ref, app in got)      # CI's log is all there is to judge a close one by
    return (f"{name}: loading it costs {cost(got):.2f} × kit-example, its budget is {may:.2f}. Load less at start (a "
            "Loader for what isn't in sight), or raise it in config/hypr/scripts/bench-budget.json and say why in the "
            f"commit. Its loads: {each}")


def check(root, folders):
    """The findings of all the apps {name: folder}, two at a time: more would slow each other's processors down."""
    may = budgets()
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        return [line for line in pool.map(lambda n: over(root, n, folders[n], may), folders) if line]


def set_budgets(costs):
    """Writes the measured costs with their margin, the other apps' lines left as they are."""
    now = budgets() if os.path.exists(FILE) else {}
    now.update({n: round(c * MARGIN, 1) for n, c in costs.items()})
    with open(FILE, "w") as f:
        json.dump(dict(sorted(now.items())), f, indent=1)
        f.write("\n")


if __name__ == "__main__":      # over()'s, in the guard
    print(over(*sys.argv[1:]) or "")
