"""The environment apple.py runs in: ~/.local/share/nightdrive/photos/icloud, made when the user first signs in, and made again when
Photos asks for other versions (requirements.txt) or Fedora's Python has changed, whose packages an environment can't use."""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import Stop

REQUIREMENTS = Path(__file__).resolve().parent / "requirements.txt"


def folder():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nightdrive/photos/icloud"


def _wanted():
    return f"{sys.version_info[0]}.{sys.version_info[1]} {hashlib.sha256(REQUIREMENTS.read_bytes()).hexdigest()}"


def ready():
    try:
        return (folder() / "made").read_text() == _wanted()
    except OSError:
        return False


def python():
    return str(folder() / "bin/python3")


def ensure(told=None):
    """The environment as it is to be; Stop when it can't be made. Beside the old one until it is whole"""
    if ready():
        return
    if told:
        told("Installing icloudpd …")
    place = folder()
    place.parent.mkdir(parents=True, exist_ok=True)
    _clear()
    new = Path(tempfile.mkdtemp(dir=place.parent, prefix=".icloud-"))
    try:
        _run([sys.executable, "-I", "-m", "venv", str(new)])
        # --require-hashes: exactly the files that were looked at, whatever the package index gives
        _run([str(new / "bin/python3"), "-I", "-m", "pip", "--isolated", "install", "--quiet", "--no-input", "--disable-pip-version-check",
              "--require-hashes", "--no-deps", "--only-binary", ":all:", "-r", str(REQUIREMENTS)])
        (new / "made").write_text(_wanted())
        old = Path(tempfile.mkdtemp(dir=place.parent, prefix=".icloud-old-"))
        if place.exists():
            place.rename(old / "icloud")
        new.rename(place)
        shutil.rmtree(old, True)
    except OSError as e:
        raise Stop("install", f"icloudpd can't be installed: {e}") from None
    finally:
        shutil.rmtree(new, True)


def _run(command):
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Stop("install", "icloudpd can't be installed: it took over ten minutes.") from None
    if r.returncode:
        why = next((line for line in reversed(r.stderr.splitlines()) if line.strip()), "no reason given").strip()
        raise Stop("install", f"icloudpd can't be installed: {why[:300]}")


def _clear():
    """What an install that was killed left"""
    for left in folder().parent.glob(".icloud-*"):
        shutil.rmtree(left, True)


def remove():
    _clear()
    shutil.rmtree(folder(), True)
