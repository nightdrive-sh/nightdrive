"""What Photos Cloud's tests share: a library and a throwaway rclone remote (a folder, or rclone's own SFTP server over it), the
`photos cloud` command, and an rclone that breaks where a test says so.

After every run the test asks assertSafe(): the library here is as it was, everything the cloud ever had whole is still
there (in its place or in its trash), and each photo on record as verified is in the cloud with those bytes."""
import contextlib
import copy
import hashlib
import json
import os
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
from cloud import conf  # noqa: E402

REAL = shutil.which("rclone")

# An rclone in front of the real one. What it breaks is in the file $RC_FAULT, "COMMAND HOW", and it breaks once, or each time
# with "COMMAND HOW always", or once after N that go well with "COMMAND HOW N":
#   down         nothing done, as with no network
#   kill         done whole, and then photos is killed before it hears of it
#   kill-before  photos is killed before anything is done
#   half         the first file copied, the second one's first half left at its own place, and an error (a remote where
#                a copy shows before it is whole)
#   full         the same, and the error is the remote's full disk
#   rot          done whole, and then the last file loses its end in the cloud, with no error at all
#   cut, short   the first half of what it prints, and an error, or none
FAKE = r"""#!/bin/bash
read -r cmd how always < "$RC_FAULT" 2>/dev/null
[[ $1 == "$cmd" ]] || exec "$RC_REAL" "$@"
if [[ $always == [1-9]* ]]; then
  echo "$cmd $how $((always - 1))" > "$RC_FAULT"
  exec "$RC_REAL" "$@"
fi
[[ $always == always ]] || rm -f "$RC_FAULT"
cat > "$RC_FAULT.list"
halve() { mkdir -p "$(dirname "$RC_BOX/$1")"; head -c "$(( $(stat -Lc %s "$RC_TOP/$1") / 2 ))" "$RC_TOP/$1" > "$RC_BOX/$1"; }
case $how in
  down) echo "2026/12/23 20:00:00 ERROR : dial tcp: connection refused" >&2; exit 1 ;;
  kill-before) kill -9 $PPID ;;
  kill) "$RC_REAL" "$@" < "$RC_FAULT.list"; kill -9 $PPID ;;
  rot) "$RC_REAL" "$@" < "$RC_FAULT.list"; halve "$(tail -n 1 "$RC_FAULT.list")" ;;
  cut|short)
    "$RC_REAL" "$@" < "$RC_FAULT.list" > "$RC_FAULT.out"
    head -c "$(( $(stat -c %s "$RC_FAULT.out") / 2 ))" "$RC_FAULT.out"
    [[ $how == short ]] && exit 0
    echo "2026/12/23 20:00:00 ERROR : connection reset by peer" >&2; exit 1 ;;
  half|full)
    head -n 1 "$RC_FAULT.list" | "$RC_REAL" "$@"
    second=$(sed -n 2p "$RC_FAULT.list"); [[ $second ]] && halve "$second"
    [[ $how == full ]] && why="write: no space left on device" || why="connection reset by peer"
    echo "2026/12/23 20:00:00 ERROR : $second: Failed to copy: $why" >&2; exit 1 ;;
esac
"""


HOMES = tempfile.TemporaryDirectory()
KEPT = {}               # {what a test begins with: (its home, what the test knows of it)}


@unittest.skipUnless(REAL, "needs rclone")
class Case(unittest.TestCase):
    KEEPS = False       # whether kept() is used: every test's home is then at the same path, which the records have in them

    def setUp(self):
        self.home = Path(HOMES.name, "home") if self.KEEPS else Path(tempfile.mkdtemp())
        if self.KEEPS:
            shutil.rmtree(self.home, True)          # a test may begin again for each of what it tries
            if self.home.exists():                  # one that failed left a folder shut: only its own failure is told
                self.home.rename(tempfile.mkdtemp(dir=HOMES.name))
            self.home.mkdir()
        self.addCleanup(shutil.rmtree, self.home, True)
        self.top, self.box = self.home / "Pictures", self.home / "box"
        self.top.mkdir()
        self.fault = self.home / "fault"
        bin_ = self.home / "bin"
        bin_.mkdir()
        (bin_ / "rclone").write_text(FAKE)
        (bin_ / "rclone").chmod(0o755)
        # No display either: by it D-Bus is found, and a run that tells of a failure would tell the user
        clean = {k: v for k, v in os.environ.items() if not k.startswith(("RCLONE_", "PHOTOS_", "XDG_", "DBUS_"))
                 and k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        clean.update(HOME=str(self.home), PHOTOS_BACKGROUND="0", RC_REAL=REAL, RC_FAULT=str(self.fault),
                     RC_BOX=str(self.box), RC_TOP=str(self.top), PATH=f"{bin_}:{os.environ['PATH']}")
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.had = set()        # what the cloud has had whole, by its bytes

    def kept(self, what, make):
        """make() fills a new home with what several tests begin with, once: the others get a copy of it. A library sent to the
        cloud is some 50 starts of rclone, which were most of these tests' time (#5998)"""
        if any(self.top.iterdir()) or self.box.exists() or conf.file().exists():
            return make()       # the test has begun by itself: it isn't only what make() makes
        if what not in KEPT:
            make()
            home = Path(HOMES.name, f"kept-{len(KEPT)}")
            shutil.copytree(self.home, home, symlinks=True)
            KEPT[what] = home, copy.deepcopy({k: v for k, v in vars(self).items() if k in ("had", "mine", "sent")})
            return None
        home, knows = KEPT[what]
        shutil.copytree(home, self.home, symlinks=True, dirs_exist_ok=True)
        vars(self).update(copy.deepcopy(knows))
        # A copy's ctime is its own: without this each photo here would look touched since it was sent
        with contextlib.closing(sqlite3.connect(self.record())) as db, db:
            for path, size, mtime in db.execute("SELECT path, size, mtime FROM photos WHERE here").fetchall():
                st = os.stat(self.top / os.fsdecode(path))
                self.assertEqual((st.st_size, st.st_mtime_ns), (size, mtime))
                db.execute("UPDATE photos SET ctime = ? WHERE path = ?", (st.st_ctime_ns, path))
        return None

    # ── The library ──

    def add(self, file, data=None):
        p = self.top / file
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if data is not None else f"photo {file}".encode() * 50)
        return p

    @staticmethod
    def tree(top):
        """{path: bytes} of a folder's files, Photos Cloud's own ones apart"""
        return {str(p.relative_to(top)): p.read_bytes() for p in Path(top).rglob("*") if p.is_file()}

    def cloud(self):
        """The library's files in the cloud"""
        return {p: b for p, b in self.tree(self.box).items() if not p.startswith(".nightdrive-cloud/")}

    def trashed(self):
        """[(path, bytes)] in the cloud's trash"""
        top = ".nightdrive-cloud/trash/"
        return sorted((p[len(top):].split("/", 2)[2], b) for p, b in self.tree(self.box).items() if p.startswith(top))

    # ── The command ──

    def run_photos(self, *args):
        return subprocess.run([str(LIB.parent / "bin/photos"), *map(str, args)], capture_output=True, text=True, timeout=120)

    def photos(self, *args, ok=True, changes=False):
        """photos cloud …'s answer; ok: whether it is to end well; changes: whether it may change the library here"""
        before = self.tree(self.top)
        r = self.run_photos("cloud", *args, "--json")
        if not changes:
            self.assertEqual(self.tree(self.top), before, "the library here was changed")
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.assertSafe()
        return json.loads(r.stdout)

    def broken(self, fault, *args):
        """An upload that something goes wrong in: its answer, None when it was killed"""
        self.fault.write_text(fault + "\n")
        r = self.run_photos("cloud", *(args or ("upload",)), "--json")
        came = Path(f"{self.fault}.list")
        self.assertTrue(came.exists(), f"{fault} never came: {r.stdout}{r.stderr}")
        came.unlink()
        self.fault.unlink(missing_ok=True)
        self.assertSafe()
        return json.loads(r.stdout) if r.stdout else None

    def set_up(self, remote=None):
        self.photos("setup", remote or self.box)

    # ── The record ──

    def record(self):
        return conf.states() / f"cloud-{json.loads(conf.file().read_text())[str(self.top)]['id']}.db"

    def reading(self):
        """Read only: sqlite makes a file that isn't there"""
        return sqlite3.connect(f"{self.record().as_uri()}?mode=ro", uri=True)

    def rows(self):
        with contextlib.closing(self.reading()) as db:
            return {os.fsdecode(p): (state, here, sha) for p, state, here, sha in
                    db.execute("SELECT path, state, here, sha256 FROM photos")}

    def under_way(self):
        """The moves begun and not settled: such a photo is at either end"""
        with contextlib.closing(self.reading()) as db:
            return {os.fsdecode(a): os.fsdecode(b) for a, b in db.execute("SELECT src, dst FROM moves")}

    def places(self):
        """{where the library has a photo that isn't here: where the cloud does}, None of a deleted one, where they differ"""
        with contextlib.closing(self.reading()) as db:
            return {b and os.fsdecode(b): os.fsdecode(a) for a, b in db.execute("SELECT path, place FROM wants")}

    # ── What has to hold ──

    def assertSafe(self):
        there = self.tree(self.box) if self.box.exists() else {}
        for data in self.had - set(there.values()):
            self.fail(f"the cloud lost {data[:40]}")
        with contextlib.suppress(FileNotFoundError, sqlite3.Error):
            moves = self.under_way()
            for p, (state, _, sha) in self.rows().items():
                if state == "verified" and sha:
                    p = p if p in there else moves.get(p, p)
                    self.assertTrue(p in there, f"{p} is on record as verified, and isn't there")
                    self.assertEqual(hashlib.sha256(there[p]).hexdigest(), sha, f"{p} is on record as verified")
                    self.had.add(there[p])

    def assertMirrored(self):
        """The cloud's library is this one"""
        self.assertEqual(self.cloud(), {p: b for p, b in self.tree(self.top).items() if not p.startswith(".photos-trash/info/")})


class Server:
    """rclone's own SFTP server over a folder: a remote that can go away in the middle, and that counts checksums itself as a
    Storage Box does.

    slow: its --bwlimit, until hurry(). What it has taken in counts as sent, also before the limit lets it through: without its
    buffer (16 MiB a file) that is some 2 MiB a file, and the 4 MiB of the limit that it saves up while it idles. A copy is
    slow only when it is well over these (#6247)"""

    def __init__(self, case, slow=None, more=""):
        self.case, self.slow, self.process = case, slow, None
        with contextlib.closing(socket.socket()) as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        word = subprocess.run([REAL, "obscure", "word"], capture_output=True, text=True, check=True).stdout.strip()
        p = case.home / ".config/rclone/rclone.conf"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"[box]\ntype = sftp\nhost = 127.0.0.1\nport = {self.port}\nuser = me\npass = {word}\n{more}")
        case.box.mkdir(exist_ok=True)
        case.addCleanup(self.stop)
        self.command = ["sftp", str(case.box), "--user=me", "--pass=word"]
        self.start()

    def start(self):
        # It writes a file in order, and a piece that comes before its turn fails after --vfs-write-wait: 1 s, too short here
        more = [f"--bwlimit={self.slow}", "--buffer-size=0", "--vfs-write-wait=5m"] if self.slow else []
        self.process = subprocess.Popen(
            [REAL, "serve", *self.command, f"--addr=127.0.0.1:{self.port}", *more], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 20
        while time.monotonic() < end:
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", self.port), 1):
                return
            time.sleep(0.05)
        raise AssertionError(f"rclone serve {self.command[0]} doesn't answer")

    def hurry(self):
        """No limit from here on (rclone's own signal for it)"""
        self.process.send_signal(signal.SIGUSR2)

    def stop(self):
        if self.process:
            self.process.send_signal(signal.SIGKILL)
            self.process.wait()
            self.process = None


class Bucket(Server):
    """An S3 server of rclone's own, whose checksums are the uploader's word: s3:bucket/lib is the box, and secret: an encrypted
    remote in it"""

    def __init__(self, case):
        super().__init__(case)
        self.stop()
        (case.home / "s3/bucket").mkdir(parents=True)
        case.box = case.home / "s3/bucket/lib"
        word = subprocess.run([REAL, "obscure", "word"], capture_output=True, text=True, check=True).stdout.strip()
        (case.home / ".config/rclone/rclone.conf").write_text(
            f"[s3]\ntype = s3\nprovider = Rclone\nendpoint = http://127.0.0.1:{self.port}/\naccess_key_id = key-of-a-test\n"
            f"secret_access_key = word-of-a-test\n[secret]\ntype = crypt\nremote = s3:bucket/secret\npassword = {word}\n")
        self.command = ["s3", str(case.home / "s3"), "--auth-key=key-of-a-test,word-of-a-test"]
        self.start()
