"""What a changed settings file does on this machine (docs/sync.md › What syncs): the command that applies it, run by
`nightdrive sync` after it wrote the files and by `ndsettings.py override|share`. An area without a line here is read
where it is used, or watched (the bar's modules, the clock, notifications, Home's favorites, the launcher's own).

A path is the file's in the folder: an area's (theme.json), or this machine's own values of it
(machines/<this machine>/theme.json), which apply as the area does. Another machine's never apply here.
"""
import os
import subprocess

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
APPLY = {
    # --changed: all that a change made here reloads (terminals, portal, the corners' shader, theme.changed), not
    # only the files that login's apply writes
    "theme.json": [os.path.join(HERE, "theme"), "apply", "--changed"],
    "bar.json": [os.path.join(HERE, "bar-style"), "apply", "--changed"],
    # hyper-keys.lua reads the keys when the config loads
    "app-keys.json": ["hyprctl", "reload"],
    # rules.lua reads the background apps (scripts/background-apps) when the config loads
    "background.json": ["hyprctl", "reload"],
    # the launcher's overrides of the apps' entries
    "apps.json": [os.path.join(ROOT, "config/fuzzel/sync-apps")],
    # LC_TIME in ~/.config/locale.conf, which other programs, Hyprland and the apps' Regional read
    "region.json": [os.path.join(HERE, "region"), "apply"],
    # hypridle reads its times only at start
    "idle.json": [os.path.join(HERE, "idle"), "restart"],
    # Files as the Open and Save window: put in place for the next login, or off at once. Never a restart of the portal
    "files.json": [os.path.join(ROOT, "plugins/files/lib/picker-setup"), "apply"],
    # the plugins turned on and off to match (their units, bar modules and keys)
    "plugins.json": [os.path.join(ROOT, "bin/nightdrive"), "plugins", "apply"],
}


def command(path, machine):
    """The command of a changed path, or None."""
    parts = path.split("/")
    if len(parts) == 3 and parts[0] == "machines":
        return APPLY.get(parts[2]) if parts[1] == machine else None
    return APPLY.get(path) if len(parts) == 1 else None


def run(paths, out, machine=None):
    """Runs each changed file's command once; a failure is a line in out, not fatal. NIGHTDRIVE_SYNC_APPLY_LOG: the
    tests' record of the paths instead of the desktop's commands."""
    if machine is None:
        import ndsettings
        machine = ndsettings.machine()
    log = os.environ.get("NIGHTDRIVE_SYNC_APPLY_LOG")
    done = set()
    env = None
    for p in sorted(set(paths)):
        cmd = command(p, machine)
        if not cmd or tuple(cmd) in done:
            continue
        done.add(tuple(cmd))
        if log:
            with open(log, "a") as f:
                f.write(p + "\n")
            continue
        if env is None:     # looked for once there is something to run: over ssh, the desktop's session (#5019)
            import session_env
            env = {**os.environ, **session_env.missing(os.environ)}
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, env=env)
        except OSError as e:
            out.append("%s failed: %s" % (os.path.basename(cmd[0]), e))
            continue
        if res.returncode:
            last = ((res.stderr or res.stdout).strip().splitlines() or ["exit %d" % res.returncode])[-1]
            out.append("%s failed: %s" % (" ".join([os.path.basename(cmd[0])] + cmd[1:]), last))
