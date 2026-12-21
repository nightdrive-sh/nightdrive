#!/usr/bin/python3 -I
"""Studio was Soundlane until 0.7 (#5274), a preview some installed: what it left under the old name moves over once,
by itself, so no song is lost and Install › Plugins shows only Studio.

  soundlane_move.py pending   exit 0 while anything of Soundlane is left (nightdrive update's test, quick)
  soundlane_move.py move      moves it over; exit 3 when Soundlane's engine was installed, so Studio is to be installed
                              in its place (nightstudio does it, then `finish`)
  soundlane_move.py finish    the old engine goes, once Studio's is installed

What moves: an open Soundlane window of this checkout is asked to quit (it saves first), and nothing moves while one
is still open; the songs, Music/Soundlane/*.soundlane, become Music/Studio/*.studio (the WAVs exported beside them go
along); a better SoundFont of the user's moves to ~/.local/share/nightdrive/studio/soundfonts; the window's old launcher
entry goes (its command is gone with the old folder), and so does the old engine's build left in the checkout (git
leaves ignored files behind); and the shared settings name Studio, in this machine's own file too: the plugin's id
(plugins.json: turned off; programs.json: installed, for sync), and its window's entry (apps.json: shown or hidden in
the launcher; app-keys.json: a Hyper key). A name Studio has already gets " (Soundlane)" added, so nothing is
overwritten and nothing is left behind. Repeatable: what has moved isn't there any more.
"""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

OLD, NEW = "soundlane", "studio"
OLD_EXT, NEW_EXT = ".soundlane", ".studio"
NEEDS_INSTALL = 3
QUIT_WAIT = 5.0          # seconds an old window gets to save and quit before it is stopped
TERM_WAIT = 3.0          # and to end once stopped
REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "config/hypr/scripts"      # the shared settings' scripts (ndsettings.py)
# The old plugin's folder in this checkout: its window, and the build git leaves there once the folder is gone
OLD_PLUGIN = REPO / "plugins" / OLD
OLD_ENTRY_ID, NEW_ENTRY_ID = f"{OLD}.desktop", "nightstudio.desktop"
# Where the windows are looked for: a test points it at a made-up one, so it never closes a window on the desk
PROC = Path(os.environ.get("SOUNDLANE_MOVE_PROC") or "/proc")


def home():
    return Path(os.path.expanduser("~"))


def data_home():
    return Path(os.environ.get("XDG_DATA_HOME") or home() / ".local/share")


def songs_dir():
    """Studio's songs folder, as bin/nightstudio sets it (STUDIO_SONGS), else worked out the same way."""
    if os.environ.get("STUDIO_SONGS"):
        return Path(os.environ["STUDIO_SONGS"])
    try:
        music = subprocess.run(["xdg-user-dir", "MUSIC"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        music = ""
    return (Path(music) if music and Path(music) != home() else home() / "Music") / "Studio"


def old_songs():
    return songs_dir().parent / "Soundlane"


def old_data():
    return data_home() / OLD


def old_engine():
    return home() / ".local/bin" / f"{OLD}-engine"


def old_entry():
    return data_home() / "applications" / f"{OLD}.desktop"


# --- An open window ---------------------------------------------------------------------------------------------------

def old_windows():
    """The pids of Quickshell instances running this checkout's Soundlane window (qs -p <repo>/plugins/soundlane/app):
    not another worktree's or a sandbox's, which aren't this update's to close."""
    app = os.fsencode(str(OLD_PLUGIN / "app"))
    pids = []
    for d in PROC.iterdir():
        if not d.name.isdigit():
            continue
        try:
            args = (d / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if args and os.path.basename(args[0]) in (b"qs", b"quickshell") \
                and any(a.rstrip(b"/") in (app, app + b"/shell.qml") for a in args[1:]):
            pids.append(int(d.name))
    return pids


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    # An ended process its parent hasn't reaped yet still takes signals: a zombie has quit. Where nothing reaps
    # orphans (a container whose first process is no init, as CI's) it stays one for good (#5632). The real /proc,
    # not PROC, which a test fills with made-up command lines only.
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return stat[stat.rindex(")") + 2:][:1] != "Z"
    except (OSError, ValueError):
        return True


def wait_gone(pid, seconds):
    end = time.monotonic() + seconds
    while alive(pid) and time.monotonic() < end:
        time.sleep(0.1)
    return not alive(pid)


def stop_old_windows():
    """True once no old window is open. Its own quit saves what is still to be saved (Studio.qml's leave); its folder
    may be gone, so it is reached by pid. One that doesn't end is said, and nothing moves under it."""
    left = []
    for pid in old_windows():
        try:
            subprocess.run(["qs", "ipc", "--pid", str(pid), "call", "leave", "quit"], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
        if not wait_gone(pid, QUIT_WAIT):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
            if not wait_gone(pid, TERM_WAIT):
                left.append(pid)
                continue
        print(f"    closed Soundlane's window (pid {pid})")
    for pid in left:
        print(f"Soundlane's window (pid {pid}) didn't close: close it, then run nightstudio again", file=sys.stderr)
    return not left


# --- Files ------------------------------------------------------------------------------------------------------------

def taken(p):
    return p.exists() or p.is_symlink()


def free_name(dest, name):
    """name in dest, or, when dest has one of that name already, "NAME (Soundlane).EXT", then "(Soundlane 2)" …"""
    if not taken(dest / name):
        return dest / name
    stem, ext = (name[:-len(Path(name).suffix)], Path(name).suffix) if Path(name).suffix else (name, "")
    n = 1
    while True:
        p = dest / f"{stem} (Soundlane{'' if n == 1 else ' %d' % n}){ext}"
        if not taken(p):
            return p
        n += 1


def move_folder(src, dest, rename=lambda n: n):
    """Each entry of src into dest (renamed by rename; a name dest has already made free), none overwritten; src goes
    once empty. Returns (moved, renamed): the new paths, and those that took another name."""
    moved, renamed = [], []
    if not src.is_dir():
        return moved, renamed
    dest.mkdir(parents=True, exist_ok=True)
    for entry in sorted(src.iterdir()):
        target = free_name(dest, rename(entry.name))
        shutil.move(str(entry), str(target))
        moved.append(target)
        if target.name != rename(entry.name):
            renamed.append(target)
    try:
        src.rmdir()
    except OSError:
        pass
    return moved, renamed


def song_name(name):
    return name[:-len(OLD_EXT)] + NEW_EXT if name.endswith(OLD_EXT) else name


def move_files():
    moved, renamed = move_folder(old_songs(), songs_dir(), song_name)
    if moved:
        print(f"    {len(moved)} file(s) from {old_songs()} to {songs_dir()}")
    for r in renamed:
        print(f"    {r.name}: Studio had one of its name")
    data = old_data()
    if data.is_dir():
        (data / "engine.tree").unlink(missing_ok=True)      # the old engine's stamp: Studio's has its own
        moved, renamed = move_folder(data / "soundfonts", data_home() / "nightdrive/studio/soundfonts")
        if moved:
            print(f"    {len(moved)} SoundFont(s) to {data_home() / 'nightdrive/studio/soundfonts'}")
        try:
            data.rmdir()
        except OSError:
            pass
    if old_entry().exists() or old_entry().is_symlink():
        old_entry().unlink()
        sync = home() / ".config/fuzzel/sync-apps"    # the launcher's list
        if os.access(sync, os.X_OK):
            subprocess.run([str(sync)], capture_output=True)
        print("    Soundlane is out of the apps")
    old_build()


def old_build():
    """The old engine's build (engine/target, ignored by git) that a pull leaves in the checkout, keeping
    plugins/soundlane there: removed once the folder is gone from git (no plugin.conf), and only that."""
    if not OLD_PLUGIN.is_dir() or taken(OLD_PLUGIN / "plugin.conf"):
        return
    target = OLD_PLUGIN / "engine/target"
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target, ignore_errors=True)
        print(f"    {target}: the old engine's build removed")
    for d in (OLD_PLUGIN / "engine", OLD_PLUGIN):
        try:
            d.rmdir()       # only an empty one: anything else in it stays
        except OSError:
            break


# --- Settings ---------------------------------------------------------------------------------------------------------

# Keys named for the plugin: plugins.json's turned off, programs.json's installed (sync) and removed marks, apps.json's
# shown or hidden in the launcher (by its window's entry)
RENAMES = {"plugins": {OLD: NEW},
           "programs": {f"plugin:{OLD}": f"plugin:{NEW}", f"removed:plugin:{OLD}": f"removed:plugin:{NEW}"},
           "apps": {OLD_ENTRY_ID: NEW_ENTRY_ID}}
# Values naming its entry: app-keys.json's {KEY: entry}, a Hyper key of the user's
VALUE_RENAMES = {"app-keys": {OLD_ENTRY_ID: NEW_ENTRY_ID}}
# What a settings file still naming Soundlane has, as text: each of the above quoted
TOKENS = [f'"{k}"' for keys in list(RENAMES.values()) + list(VALUE_RENAMES.values()) for k in keys]


def settings_files(nd):
    return [p for area in list(RENAMES) + list(VALUE_RENAMES) for p in (nd.path(area), nd.here_path(area))]


def settings_left(nd):
    """Whether a settings file still names Soundlane; read as text, so a launch doesn't parse them each time."""
    for p in settings_files(nd):
        try:
            text = Path(p).read_text()
        except OSError:
            continue
        if any(t in text for t in TOKENS):
            return True
    return False


def move_settings(nd):
    """Each key renamed in the shared file and this machine's own, as it is: a value Studio has already wins. Under the
    settings' lock; the folder syncs, and as keys of a JSON file the rename merges with other machines' changes."""
    with nd._locked():
        for area, keys in RENAMES.items():
            for p in (nd.path(area), nd.here_path(area)):
                values = nd._load(p)
                if not any(k in values for k in keys):
                    continue
                for old, new in keys.items():
                    if old in values:
                        v = values.pop(old)
                        values.setdefault(new, v)
                nd._write(p, values)
                print(f"    {p}: Soundlane's entry is Studio's")
        for area, names in VALUE_RENAMES.items():
            for p in (nd.path(area), nd.here_path(area)):
                values = nd._load(p)
                changed = {k: names[v] for k, v in values.items() if isinstance(v, str) and v in names}
                if changed:
                    nd._write(p, dict(values, **changed))
                    print(f"    {p}: Soundlane's entry is Studio's")


def ndsettings():
    if not (SCRIPTS / "ndsettings.py").exists():
        return None
    sys.path.insert(0, str(SCRIPTS))
    import ndsettings as nd
    return nd


# --- Commands ---------------------------------------------------------------------------------------------------------

def pending(nd):
    return any(taken(p) for p in (old_songs(), old_data(), old_engine(), old_entry())) \
        or ((OLD_PLUGIN / "engine/target").is_dir() and not taken(OLD_PLUGIN / "plugin.conf")) \
        or bool(old_windows()) or bool(nd and settings_left(nd))


def main(argv):
    cmd = argv[0] if argv else ""
    nd = ndsettings()
    if cmd == "pending":
        return 0 if pending(nd) else 1
    if cmd == "move":
        if not pending(nd):
            return 0
        print("Studio was called Soundlane: moving what it left over")
        if not stop_old_windows():
            return 1
        move_files()
        if nd:
            move_settings(nd)
        return NEEDS_INSTALL if old_engine().exists() else 0
    if cmd == "finish":
        old_engine().unlink(missing_ok=True)
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
