#!/usr/bin/python3 -I
"""Studio was Soundlane until 0.7 (#5274), a preview some installed: what it left under the old name moves over once,
by itself, so no song is lost and Install › Plugins shows only Studio.

  soundlane_move.py pending   exit 0 while anything of Soundlane is left (nightdrive update's test, quick)
  soundlane_move.py move      moves it over; exit 3 when Soundlane's engine was installed, so Studio is to be installed
                              in its place (nightstudio does it, then `finish`)
  soundlane_move.py finish    the old engine goes, once Studio's is installed

What moves: an open Soundlane window is asked to quit (it saves first); the songs, Music/Soundlane/*.soundlane, become
Music/Studio/*.studio (the WAVs exported beside them go along); a better SoundFont of the user's moves to
~/.local/share/nightdrive/studio/soundfonts; the window's old launcher entry goes (its command is gone with the old
folder); and the shared settings' plugin id (plugins.json: turned off; programs.json: installed, for sync) becomes
studio, in this machine's own file too. A file Studio already has of the same name stays where it was, said, never
overwritten. Repeatable: what has moved isn't there any more.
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
# The shared settings' scripts (ndsettings.py), from the plugin's folder in the repo
SCRIPTS = Path(__file__).resolve().parents[2] / "config/hypr/scripts"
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
    """The pids of Quickshell instances running Soundlane's window (qs -p …/plugins/soundlane/app)."""
    pids = []
    for d in PROC.iterdir():
        if not d.name.isdigit():
            continue
        try:
            args = (d / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if args and os.path.basename(args[0]) in (b"qs", b"quickshell") \
                and any(b"/plugins/soundlane/app" in a for a in args[1:]):
            pids.append(int(d.name))
    return pids


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def stop_old_windows():
    for pid in old_windows():
        # Its own quit saves what is still to be saved (Studio.qml's leave); its folder may be gone, so by pid
        subprocess.run(["qs", "ipc", "--pid", str(pid), "call", "leave", "quit"], capture_output=True, timeout=10)
        end = time.monotonic() + QUIT_WAIT
        while alive(pid) and time.monotonic() < end:
            time.sleep(0.1)
        if alive(pid):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        print(f"    closed Soundlane's window (pid {pid})")


# --- Files ------------------------------------------------------------------------------------------------------------

def move_folder(src, dest, rename=lambda n: n):
    """Each entry of src into dest (renamed by rename), none overwritten; src goes once empty. Returns (moved, kept)."""
    moved, kept = [], []
    if not src.is_dir():
        return moved, kept
    dest.mkdir(parents=True, exist_ok=True)
    for entry in sorted(src.iterdir()):
        target = dest / rename(entry.name)
        if target.exists() or target.is_symlink():
            kept.append(entry)
            continue
        shutil.move(str(entry), str(target))
        moved.append(target)
    try:
        src.rmdir()
    except OSError:
        pass
    return moved, kept


def song_name(name):
    return name[:-len(OLD_EXT)] + NEW_EXT if name.endswith(OLD_EXT) else name


def move_files():
    moved, kept = move_folder(old_songs(), songs_dir(), song_name)
    if moved:
        print(f"    {len(moved)} file(s) from {old_songs()} to {songs_dir()}")
    for k in kept:
        print(f"    kept {k}: Studio has one of that name", file=sys.stderr)
    data = old_data()
    if data.is_dir():
        (data / "engine.tree").unlink(missing_ok=True)      # the old engine's stamp: Studio's has its own
        moved, kept = move_folder(data / "soundfonts", data_home() / "nightdrive/studio/soundfonts")
        if moved:
            print(f"    {len(moved)} SoundFont(s) to {data_home() / 'nightdrive/studio/soundfonts'}")
        for k in kept:
            print(f"    kept {k}: Studio has one of that name", file=sys.stderr)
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


# --- Settings ---------------------------------------------------------------------------------------------------------

# Keys named for the plugin: plugins.json's turned off, programs.json's installed (sync) and removed marks
RENAMES = {"plugins": {OLD: NEW},
           "programs": {f"plugin:{OLD}": f"plugin:{NEW}", f"removed:plugin:{OLD}": f"removed:plugin:{NEW}"}}


def settings_files(nd):
    return [p for area in RENAMES for p in (nd.path(area), nd.here_path(area))]


def settings_left(nd):
    """Whether a settings file still names Soundlane; read as text, so a launch doesn't parse them each time."""
    for p in settings_files(nd):
        try:
            text = Path(p).read_text()
        except OSError:
            continue
        if f'"{OLD}"' in text or f':{OLD}"' in text:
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


def ndsettings():
    if not (SCRIPTS / "ndsettings.py").exists():
        return None
    sys.path.insert(0, str(SCRIPTS))
    import ndsettings as nd
    return nd


# --- Commands ---------------------------------------------------------------------------------------------------------

def pending(nd):
    return any(p.exists() or p.is_symlink() for p in (old_songs(), old_data(), old_engine(), old_entry())) \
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
        stop_old_windows()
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
