#!/usr/bin/env python3
"""Studio's songs to the Hub (#5328): each song exported as AAC, for Companion's Studio view to list and play.

    songsync.py sync [--songs DIR] [--wait]   -> {"exported", "moved", "deleted", "later", "off", "errors"}
    songsync.py plan [--songs DIR]            -> {"actions": [[what, stem, ...]], "off"}: what sync would do

The window runs `sync` once its song has been saved and left alone for a minute (HubSync.qml), and when it opens; on
quitting with a song saved since, `sync --wait`, which waits out that minute itself. Each prints one JSON line.

- The exports are in ~/.local/share/nightdrive/studio-hub/<host>/, which the Hub syncs (config/hub/lib/studio_rule.py):
  NAME.m4a and NAME.json beside it (the song's name inside, its length in seconds, when the song changed, and the
  sha256 of the .studio file it was made from), NAME being the song file's. Each computer writes only its own folder,
  so two computers' songs of one name never meet, and a song missing here never deletes another computer's.
- A song is exported when its file isn't the one its export was made from (the sha), once it has been left alone for
  QUIET seconds: a song being edited isn't rendered again at every save. One unchanged since is skipped.
- A renamed song (its file gone, a new one with the same sha) takes its export along rather than rendering it again;
  a deleted song's export goes.
- Off (Studio's setting hubSync false, or no Hub set up while it isn't set): nothing is exported, and this computer's
  exports go from the folder, so the Hub takes them off the other devices too.
- The render is the engine's own offline export (`nightstudio render`, no sound card), then ffmpeg makes the AAC:
  the WAV is made in a temporary folder, the .m4a written hidden beside its place and renamed, so the Hub never sends
  half a file.
"""
import fcntl
import hashlib
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(1, str(REPO / "config/hypr/scripts"))
import ndsettings  # noqa: E402

EXT = ".studio"
QUIET = 60              # seconds a song is left alone before it is exported: edits come in bursts
WAIT_MAX = 15 * 60      # --wait gives up after this long of a song still being edited (the window open again)
RENDER_TIMEOUT = 600    # seconds the engine may take for one song (a long one renders in a few)
ENCODE_TIMEOUT = 300
BITRATE = "160k"
AREA = "studio"
KEY = "hubSync"


def songs_dir(arg=None):
    if arg:
        return Path(arg)
    if os.environ.get("STUDIO_SONGS"):
        return Path(os.environ["STUDIO_SONGS"])
    try:
        music = subprocess.run(["xdg-user-dir", "MUSIC"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        music = ""
    return Path(music if music and music != str(Path.home()) else Path.home() / "Music") / "Studio"


def hub_root():
    """The Hub's Studio folder (studio_rule.py), under the home whatever XDG_DATA_HOME says, as the other rules'."""
    return Path(os.environ.get("STUDIO_HUB_DIR") or Path.home() / ".local/share/nightdrive/studio-hub")


def host():
    # The Hub's own name for this computer (config/hub/lib/apps.py host)
    return os.environ.get("NIGHTDRIVE_HOST") or socket.gethostname().split(".")[0] or "this computer"


def hub_set():
    conf = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive/hub.json"
    return conf.is_file()


def wanted():
    """Studio's switch (Sync songs to Hub): its value when set, else on where a Hub is set up."""
    value = ndsettings.get(AREA, KEY)
    return value if isinstance(value, bool) else hub_set()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def inner_name(path):
    try:
        with open(path, encoding="utf-8") as f:
            project = json.load(f)
    except (OSError, ValueError):
        return None
    return str(project.get("name") or "") or None if isinstance(project, dict) else None


def read_meta(path):
    try:
        with open(path, encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def write_atomic(path, data):
    tmp = path.with_name("." + path.name + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def exports(out):
    """{stem: meta} of this computer's exports, each with its .m4a there; a lone file is listed too (meta {}), to go."""
    found = {}
    if not out.is_dir():
        return found
    for p in out.iterdir():
        if p.name.startswith(".") or p.suffix not in (".json", ".m4a"):
            continue
        meta = found.setdefault(p.stem, {})
        if p.suffix == ".json":
            meta.update(read_meta(p) or {})
    for stem, meta in found.items():
        if not ((out / (stem + ".m4a")).is_file() and (out / (stem + ".json")).is_file()):
            meta.clear()        # half an export: made again, or removed
    return found


def plan(songs, out, on, now=None):
    """What a sync does, in order: ("export", stem), ("move", old, new), ("delete", stem), ("later", stem, seconds)
    and ("skip", stem). Reads only, so the rules are testable without a render."""
    now = time.time() if now is None else now
    have = exports(out)
    if not on:
        return [("delete", stem) for stem in sorted(have)]
    here = {}
    if songs.is_dir():
        for p in sorted(songs.glob("*" + EXT)):
            if p.is_file() and not p.name.startswith("."):
                here[p.stem] = p
    gone = {stem: meta for stem, meta in have.items() if stem not in here}
    actions = []
    for stem, path in here.items():
        try:
            st = path.stat()
            digest = sha(path)
        except OSError:
            continue
        meta = have.get(stem)
        if meta and meta.get("sha") == digest:
            actions.append(("skip", stem))
            continue
        old = next((g for g, m in gone.items() if m.get("sha") == digest), None)
        if old is not None:
            # Renamed: the same file under another name. Its export goes along at once, quiet or not
            actions.append(("move", old, stem))
            del gone[old]
            continue
        left = QUIET - (now - st.st_mtime)
        if left > 0:
            actions.append(("later", stem, round(left, 1)))
        else:
            actions.append(("export", stem))
    actions.extend(("delete", stem) for stem in sorted(gone))
    return actions


def render_cmd():
    """The engine's offline export: nightstudio's render (the development build when newer, as the window's)."""
    own = os.environ.get("STUDIO_RENDER")      # a test's stand-in: a command, then SONG WAV
    return shlex.split(own) if own else [str(HERE.parent / "bin/nightstudio"), "render"]


def wav_seconds(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def export(song, stem, out):
    """The song rendered and encoded into out/STEM.m4a with its STEM.json."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg isn't installed")
    digest = sha(song)
    changed = song.stat().st_mtime
    name = inner_name(song) or stem
    with tempfile.TemporaryDirectory(prefix="studio-export-") as tmp:
        wav = Path(tmp) / "song.wav"
        p = subprocess.run(["nice", "-n", "10"] + render_cmd() + [str(song), str(wav)],
                           capture_output=True, text=True, timeout=RENDER_TIMEOUT)
        if p.returncode or not wav.is_file():
            raise RuntimeError("the engine couldn't render it: " + (p.stderr or p.stdout).strip()[-200:])
        seconds = wav_seconds(wav)
        out.mkdir(parents=True, exist_ok=True)
        part = out / ("." + stem + ".m4a.part")
        # faststart: the index first, so Companion's player starts before it has the whole file
        p = subprocess.run(["nice", "-n", "10", ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(wav), "-vn",
                            "-c:a", "aac", "-b:a", BITRATE, "-metadata", "title=" + name,
                            "-movflags", "+faststart", "-f", "mp4", str(part)],
                           capture_output=True, text=True, timeout=ENCODE_TIMEOUT)
        if p.returncode or not part.is_file():
            part.unlink(missing_ok=True)
            raise RuntimeError("ffmpeg couldn't encode it: " + p.stderr.strip()[-200:])
    os.replace(part, out / (stem + ".m4a"))
    meta = {"name": name, "seconds": round(seconds, 2), "changed": int(changed), "sha": digest}
    write_atomic(out / (stem + ".json"), (json.dumps(meta, ensure_ascii=False, indent=1) + "\n").encode())


def move(out, old, new, song):
    """A renamed song's export to its new name, with the name inside it now."""
    meta = read_meta(out / (old + ".json")) or {}
    meta["name"] = inner_name(song) or new
    os.replace(out / (old + ".m4a"), out / (new + ".m4a"))
    write_atomic(out / (new + ".json"), (json.dumps(meta, ensure_ascii=False, indent=1) + "\n").encode())
    (out / (old + ".json")).unlink(missing_ok=True)


def delete(out, stem):
    # Its description first: Companion lists a song by it, so a half-deleted one isn't listed
    for ext in (".json", ".m4a"):
        (out / (stem + ext)).unlink(missing_ok=True)


def lock(wait):
    """One sync at a time on this computer: the window's and one left running after it quit."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nightdrive/studio"
    state.mkdir(parents=True, exist_ok=True)
    f = open(state / "songsync.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
    except BlockingIOError:
        f.close()
        return None
    return f


def sync(songs, wait=False):
    out = hub_root() / host()
    on = wanted()
    held = lock(wait)
    if held is None:
        return {"busy": True}
    result = {"exported": [], "moved": [], "deleted": [], "later": None, "off": not on, "errors": []}
    deadline = time.time() + WAIT_MAX
    with held:
        while True:
            actions = plan(songs, out, on)
            for a in actions:
                try:
                    if a[0] == "export":
                        export(songs / (a[1] + EXT), a[1], out)
                        result["exported"].append(a[1])
                    elif a[0] == "move":
                        move(out, a[1], a[2], songs / (a[2] + EXT))
                        result["moved"].append([a[1], a[2]])
                    elif a[0] == "delete":
                        delete(out, a[1])
                        result["deleted"].append(a[1])
                except (OSError, RuntimeError, subprocess.SubprocessError, wave.Error, EOFError) as e:
                    result["errors"].append("%s: %s" % (a[1], e))
            later = [a[2] for a in actions if a[0] == "later"]
            result["later"] = min(later) if later else None
            if not (wait and later) or time.time() + min(later) > deadline:
                break
            time.sleep(min(later) + 1)
    if out.is_dir() and not any(out.iterdir()):
        out.rmdir()     # no song left here: the Hub's folder has no empty one of this computer's
    return result


def main(argv):
    args = list(argv)
    wait = "--wait" in args
    if wait:
        args.remove("--wait")
    folder = None
    if "--songs" in args:
        i = args.index("--songs")
        if i + 1 >= len(args):
            return usage()
        folder = args[i + 1]
        del args[i:i + 2]
    if args == ["sync"]:
        print(json.dumps(sync(songs_dir(folder), wait)))
    elif args == ["plan"]:
        on = wanted()
        print(json.dumps({"actions": plan(songs_dir(folder), hub_root() / host(), on), "off": not on}))
    else:
        return usage()
    return 0


def usage():
    print("usage: songsync.py sync [--songs DIR] [--wait] | plan [--songs DIR]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
