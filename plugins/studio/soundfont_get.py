#!/usr/bin/python3 -I
"""Studio's better SoundFont (#5290): GeneralUser GS, downloaded at the user's click into Studio's SoundFont folder,
where the engine prefers it to the system's FluidR3 (engine/src/sampled.rs). Nothing of it is in the repo or the
package: 31 MB.

  soundfont_get.py get    downloads it, printing JSON lines: {"got": BYTES, "size": BYTES} as it comes, then
                          {"done": PATH}, or {"error": WORDS} and exit 1

Why GeneralUser GS and not MuseScore General (both by S. Christian Collins): rendered through Studio's own player
(rustysynth), MuseScore General's piano came out some 30 dB quieter than its other instruments, and it is 216 MB as
.sf2 (rustysynth can't read the 38 MB .sf3). GeneralUser GS kept its instruments within 4 dB of each other (FluidR3:
9 dB), its piano in stereo that holds together in mono (FluidR3's cancels), and is updated (2.0.3, 2026).

Its licence (LICENSE.txt, saved beside it): free to use for music, private or commercial, and in software. Downloaded
from its author's GitHub repository at a fixed commit and checked against its SHA-256, so it is always the file
listened to here.
"""
import fcntl
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

COMMIT = "684543d5e5efaef08d02be50dcda8d552478fa60"     # GeneralUser GS 2.0.3
BASE = f"https://github.com/mrbumpy409/GeneralUser-GS/raw/{COMMIT}"
# What is downloaded, in this order: the licence (small) first, so the bank never lies there without it
FILES = [
    {"url": f"{BASE}/documentation/LICENSE.txt", "name": "GeneralUser-GS-LICENSE.txt", "size": 2317,
     "sha256": "7b32efefdf95ce38a043799f0659853ddc00fbaa14d8c50f0aca16b9b8b405be"},
    {"url": f"{BASE}/GeneralUser-GS.sf2", "name": "GeneralUser-GS.sf2", "size": 32319396,
     "sha256": "9575028c7a1f589f5770fccc8cff2734566af40cd26ed836944e9a5152688cfe"},
]
CHUNK = 256 * 1024
TIMEOUT = 30                # seconds a stalled connection is waited for
STEP = 1 << 20              # a progress line about every MB


def folder() -> Path:
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local/share")
    return Path(data) / "nightdrive/studio/soundfonts"


def say(**kw):
    print(json.dumps(kw), flush=True)


def fetch(item: dict, dest: Path, done: int, total: int) -> int:
    """One file into dest, written beside it as .part and moved over only once its checksum matches. Returns the bytes
    counted so far over all files."""
    target = dest / item["name"]
    part = dest / ("." + item["name"] + ".part")
    digest = hashlib.sha256()
    req = urllib.request.Request(item["url"], headers={"User-Agent": "Nightdrive-Studio"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r, open(part, "wb") as out:
            last = done
            while chunk := r.read(CHUNK):
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if done - last >= STEP:
                    say(got=done, size=total)
                    last = done
        if digest.hexdigest() != item["sha256"]:
            raise ValueError(f"{item['name']} came different from the one expected (its checksum doesn't match)")
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
    return done


def get(files=None, dest: Path | None = None) -> Path:
    files = files or FILES
    dest = dest or folder()
    dest.mkdir(parents=True, exist_ok=True)
    # One download at a time: a second into the same .part would truncate it under the first, whose checksum (of the
    # bytes it read, not of the file) would still pass. Released when the process ends, however it ends.
    lock = open(dest / ".download.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise RuntimeError("another download of it is under way") from None
    with lock:
        total = sum(f["size"] for f in files)
        done = 0
        for item in files:
            done = fetch(item, dest, done, total)
        say(got=total, size=total)
    return dest / files[-1]["name"]


def main(argv) -> int:
    if argv[1:] != ["get"]:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        say(done=str(get()))
        return 0
    except Exception as e:   # noqa: BLE001: whatever stopped it is shown to the user in words
        reason = getattr(e, "reason", None) or e
        say(error=f"The download failed: {reason}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
