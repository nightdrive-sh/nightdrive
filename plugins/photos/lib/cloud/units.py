"""Photos Cloud's runs apart from the window: the timer (systemd/nightdrive-photos-cloud.timer), on while the library has a cloud
and sends to it by itself, and a run the window starts, which goes on when the window is closed."""
import os
import pwd
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import library

from . import Stop, conf, progress, state

HERE = Path(__file__).resolve().parents[1]
SYSTEMD = HERE.parent / "systemd"
UNIT = "nightdrive-photos-cloud"
QUIET = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}


def own_home():
    """Whether HOME is the user's own: from a throwaway one (a test's, testwin's) the user's units aren't touched"""
    try:
        return os.path.realpath(Path.home()) == os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        return False


def _systemctl(*args):
    try:
        return subprocess.run(["systemctl", "--user", *args], timeout=30, **QUIET).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def every():
    """How often the timer runs, in minutes, for what the window and the terminal say of it"""
    got = re.search(r"^OnUnitInactiveSec=(\d+)min$", (SYSTEMD / f"{UNIT}.timer").read_text(encoding="utf-8"), re.MULTILINE)
    return int(got.group(1))


def follow():
    """The timer after the settings: on or off. Only for the user's usual library, which is the one it runs for"""
    if not own_home() or os.environ.get("PHOTOS_DIR"):
        return
    got = conf.get(str(library.root()))
    if got and got.get("auto") is not False:
        _systemctl("link", str(SYSTEMD / f"{UNIT}.service"))
        _systemctl("enable", "--now", str(SYSTEMD / f"{UNIT}.timer"))
    else:
        _systemctl("disable", "--now", f"{UNIT}.timer")


def start(root, args):
    """photos cloud ARGS on its own. How it goes is in the record, progress.py's file and ended.py's"""
    cloud = (conf.looks if args[0] == "refresh" else conf.need)(root)["id"]
    if state.running(cloud):
        # The timer's own, which begins at once when a cloud is set up
        if args[0] == "upload" and "--deleted" not in args and (progress.read(cloud) or {}).get("what") == "upload":
            return
        raise Stop("busy", "Photos Cloud is at work already.")
    apart(root, ["cloud", *args], f"{UNIT}-now", "the cloud, as asked in the window")


def apart(root, args, unit, what):
    """photos ARGS as a process of its own, which outlives the window and the terminal it was asked in"""
    command = [sys.executable, "-I", str(HERE / "photos.py"), *args]
    if own_home() and shutil.which("systemd-run"):
        env = [f"--setenv=PHOTOS_DIR={root}"] if os.environ.get("PHOTOS_DIR") else []
        try:
            if subprocess.run(["systemd-run", "--user", "--collect", f"--unit={unit}", "--property=Nice=10",
                               f"--description=Nightdrive Photos: {what}", *env, "--", *command],
                              timeout=20, **QUIET).returncode == 0:
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
    subprocess.Popen(command, start_new_session=True, **QUIET)


def stop(cloud):
    """Ends an upload under way, which the next one goes on with (run.settle), or a look at another computer's cloud. Not one that has begun to make room: its photos
    would be out of their places until the next run"""
    got = progress.read(cloud)
    if not got or got["what"] not in ("upload", "share", "refresh"):
        return
    try:
        if b"photos.py" in Path(f"/proc/{got['pid']}/cmdline").read_bytes():
            os.kill(got["pid"], signal.SIGTERM)
    except OSError:
        pass
