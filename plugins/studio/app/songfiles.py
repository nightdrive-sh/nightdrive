#!/usr/bin/env python3
"""Studio's songs as files (#5301): duplicate, rename, move to the trash and back, for the load menu (SongsPanel).

    songfiles.py duplicate SONG          -> {"path", "name"}: "NAME copy.studio" beside it, its name inside too
    songfiles.py rename SONG NAME        -> {"path", "name"}: the file and the name inside, its WAV with it
    songfiles.py trash SONG [--keep F]...-> {"items": [{"origin", "id"}]}: the song, its WAV and takes, to the trash
    songfiles.py restore ID...           -> {"paths": [...]}: back where they were

Each prints one JSON line, or {"error": "..."} with exit 1. The window runs it only once the engine has done the
saves sent before (SongFiles.qml), so a save never lands on a song after it was moved.

The trash is freedesktop.org's (Files, Nautilus and `gio trash` share it): a file goes to Trash/files and a
NAME.trashinfo in Trash/info says where it was. An id is that info file's path, which restore takes back. A folder on
another disk than home's trash goes through `gio trash` instead, which knows that disk's own trash; it gets no id,
so it has no Undo (the trash still has it).

A song's WAV is its Export, named for the song's name inside ("NAME.wav" beside it): it goes to the trash with the
song, as a render of it is no use without it and Undo brings both back; a rename takes it along.

A song's takes (#5338) are its audio clips' WAVs in the songs' folder's Audio/ (AudioTakes.qml records them there), a
clip's file relative to the songs' folder. Trash takes those no other song's clips use (a duplicate shares them, as a
take is never changed) along with the song, in the same items, so Undo brings them back too. A file outside Audio/ is
never taken, nor any take while another song there can't be read: it might use it. --keep names a clip's file the
window still needs though no song on disk has it (the open song's Undo or Revert brings it back: SongFiles.qml).

Restore moves nothing unless all of it can go back: a song back without its take would play whatever was recorded
under the take's name since (the name was free again).
"""
import datetime
import errno
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote

EXT = ".studio"


def out(obj, code=0):
    print(json.dumps(obj))
    sys.exit(code)


def fail(text):
    out({"error": text}, 1)


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write(path, project):
    """Written beside and moved over, as the engine saves (serve.rs: save): never half a song."""
    tmp = str(path) + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(project, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def wav_name(name):
    """A song's name as Export names its WAV (Studio.qml: exportSong)."""
    return name.replace("/", "-").replace("\\", "-")


def inner_name(song):
    try:
        project = read(song)
    except (OSError, ValueError):
        return None
    return str(project.get("name") or "") if isinstance(project, dict) else None


def wav_of(song, project):
    """The song's Export beside it, when it is there and surely its own: Export names it for the name inside, which
    another song may have too (the demo written again, a copy renamed by hand, a name changed in ⌘,). Then it is
    left alone, never taken along with the wrong song."""
    name = str(project.get("name") or "") if isinstance(project, dict) else ""
    stem = wav_name(name) or song.stem
    wav = song.with_name(stem + ".wav")
    if not wav.is_file():
        return None
    for other in song.parent.glob("*" + EXT):
        if other != song and (wav_name(inner_name(other) or "") or other.stem) == stem:
            return None
    return wav


def takes_of(folder, project):
    """The resolved paths of the WAVs project's audio clips play, as the engine finds them (clips.rs: path)."""
    found = set()
    tracks = project.get("tracks") if isinstance(project, dict) else None
    for t in tracks if isinstance(tracks, list) else []:
        clips = t.get("clips") if isinstance(t, dict) else None
        for c in clips if isinstance(clips, list) else []:
            f = c.get("file") if isinstance(c, dict) else None
            if isinstance(f, str) and f:
                found.add((folder / f).resolve())
    return found


def own_takes(song, project, keep=()):
    """The song's takes no other song in its folder uses, nor the window (keep): in the Audio folder, there, sorted
    (the order trashed)."""
    folder = song.parent
    audio = (folder / "Audio").resolve()
    mine = {p for p in takes_of(folder, project) if p.parent == audio and p.is_file()}
    mine -= {(folder / k).resolve() for k in keep}
    for other in folder.glob("*" + EXT):
        if not mine:
            break
        if other == song:
            continue
        try:
            mine -= takes_of(folder, read(other))
        except (OSError, ValueError):
            return []
    return sorted(mine)


def check_name(name):
    """A song's name as a file name: no folders in it, not hidden, not empty."""
    name = name.strip()
    if not name or name in (".", "..") or name.startswith(".") or "/" in name or "\0" in name:
        fail("A song's name can't be empty, start with a dot or have a / in it")
    if len(os.fsencode(name + EXT)) > 255:
        fail("That name is too long")
    return name


def free(folder, base):
    """base, or base 2, base 3 …: the first name with no song of it in folder."""
    name, n = base, 2
    while (folder / (name + EXT)).exists():
        name = f"{base} {n}"
        n += 1
    return name


def song_arg(arg):
    p = Path(arg)
    if p.suffix != EXT or not p.is_file():
        fail(f"No song at {arg}")
    return p


def duplicate(src):
    try:
        project = read(src)
    except (OSError, ValueError) as e:
        fail(f"Couldn't read {src.name}: {e}")
    name = free(src.parent, src.stem + " copy")
    dst = src.with_name(name + EXT)
    if isinstance(project, dict):
        project["name"] = name
    write(dst, project)
    out({"path": str(dst), "name": name})


def rename(src, name):
    name = check_name(name)
    dst = src.with_name(name + EXT)
    if dst.exists() and not dst.samefile(src):
        fail(f"There is a song called {name} already")
    try:
        project = read(src)
    except (OSError, ValueError) as e:
        fail(f"Couldn't read {src.name}: {e}")
    wav = wav_of(src, project)
    if isinstance(project, dict):
        project["name"] = name
    # The new file first, then the old one goes: a failure between leaves both, never neither
    write(dst, project)
    if dst != src:
        src.unlink()
    if wav:
        new_wav = dst.with_name(wav_name(name) + ".wav")
        if not new_wav.exists():
            wav.rename(new_wav)
    out({"path": str(dst), "name": name})


def home_trash():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash"


def trash_one(path):
    """path to home's trash: its id, or None when it went through gio (another disk)."""
    trash = home_trash()
    files, info = trash / "files", trash / "info"
    files.mkdir(parents=True, exist_ok=True, mode=0o700)
    info.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.stat().st_dev != files.stat().st_dev:
        subprocess.run(["gio", "trash", "--", str(path)], check=True, capture_output=True)
        return None
    # The info file is made first, exclusively, so its name is ours: another trash at the same moment takes the next
    stem, n = path.name, 1
    while True:
        name = stem if n == 1 else f"{path.stem} ({n}){path.suffix}"
        info_file = info / (name + ".trashinfo")
        try:
            fd = os.open(info_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            n += 1
            continue
        if (files / name).exists():
            os.close(fd)
            os.unlink(info_file)
            n += 1
            continue
        break
    when = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    with os.fdopen(fd, "w") as f:
        f.write(f"[Trash Info]\nPath={quote(str(path.resolve()))}\nDeletionDate={when}\n")
    try:
        os.rename(path, files / name)
    except OSError as e:
        os.unlink(info_file)
        if e.errno != errno.EXDEV:
            raise
        subprocess.run(["gio", "trash", "--", str(path)], check=True, capture_output=True)
        return None
    return str(info_file)


def trash(song, keep=()):
    try:
        project = read(song)
    except (OSError, ValueError):
        project = None
    # An unreadable song goes alone: what it uses is unknown
    along = [wav_of(song, project)] + own_takes(song, project, keep) if project is not None else []
    items = []
    for p in [song] + [p for p in along if p]:
        try:
            items.append({"origin": str(p), "id": trash_one(p)})
        except (OSError, subprocess.CalledProcessError) as e:
            if p == song:
                fail(f"Couldn't move {song.name} to the trash: {e}")
    out({"items": items})


def restore(ids):
    trash = home_trash()
    found = []
    for i in ids:
        info_file = Path(i)
        # Only an info file of home's trash: an id is never a path elsewhere to move things from
        if info_file.parent != trash / "info" or info_file.suffix != ".trashinfo" or not info_file.is_file():
            fail(f"Not in the trash: {i}")
        origin = None
        for line in info_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("Path="):
                origin = Path(unquote(line[5:]))
        item = trash / "files" / info_file.stem
        if origin is None or not item.exists():
            fail(f"Not in the trash: {info_file.stem}")
        if origin.exists():
            fail(f"There is a {origin.name} there already")
        found.append((info_file, item, origin))
    # All checked first: none goes back unless all can
    paths = []
    for info_file, item, origin in found:
        origin.parent.mkdir(parents=True, exist_ok=True)
        os.rename(item, origin)
        info_file.unlink()
        paths.append(str(origin))
    out({"paths": paths})


def main(argv):
    if len(argv) == 2 and argv[0] == "duplicate":
        duplicate(song_arg(argv[1]))
    elif len(argv) == 3 and argv[0] == "rename":
        rename(song_arg(argv[1]), argv[2])
    elif len(argv) >= 2 and argv[0] == "trash" and len(argv) % 2 == 0 and all(a == "--keep" for a in argv[2::2]):
        trash(song_arg(argv[1]), argv[3::2])
    elif len(argv) >= 2 and argv[0] == "restore":
        restore(argv[1:])
    else:
        fail("usage: songfiles.py duplicate SONG | rename SONG NAME | trash SONG [--keep FILE]... | restore ID...")


if __name__ == "__main__":
    main(sys.argv[1:])
