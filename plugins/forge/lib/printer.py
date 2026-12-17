"""The printer behind Forge (#4468): its settings and key, and what a driver answers. OctoPrint is the first driver
(octoprint.py); another one (Moonraker, PrusaLink) is a class with the same methods.

  status()           a dict as STATUS below, never an error: a printer that is off is a state
  start(path, name)  connects the printer if needed, sends the G-code as `name` and prints it
  pause(), resume(), stop()
  camera()           a picture's bytes; PrinterError when there is no camera
  look()             status(), but PrinterError when the printer's server can't be asked: the watch must not take a server
                     out of reach, or a locked keyring, for a print that failed
  outcome(name, since)   how the server remembers the print of `name` that ended after `since` (Unix time): {"done": bool,
                     "seconds": n or None}, None when it doesn't

and for a print that begins later (later.py), with the files on the server by their paths there:
  ready()            connects the printer if needed; PrinterError when it can't print now
  connect()
  send(path, name)   the G-code as `name`, without printing it
  files(folder)      the names in it, none when there is no such folder
  move(name, to), delete(name)   False when there is no such file
  run(name)          prints it; False when the printer isn't ready
  printed_since(t)   whether anything on the server has been printed since
"""
import json
import os
import shutil
import subprocess
import sys
import threading

KEYRING_SERVICE = "nightdrive-forge"
KEYRING_CHECK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "kit", "keyring.py")
DEADLINE = 3.0              # seconds for a status, whatever the network does

# `state`: "unset" no printer in the settings · "offline" its server doesn't answer · "off" the server is up, the printer
# isn't connected to it · "idle" · "printing" · "paused" · "error" (message says which). `busy`: a job is on the bed.
# progress 0–100, left and elapsed in seconds, all null without a job. `done`: idle, the last job finished. position and
# size: how many bytes of the G-code have been read, and how many it has (cli.py makes the layer of them).
STATUS = {"state": "offline", "busy": False, "done": False, "file": None, "progress": None, "left": None,
          "elapsed": None, "position": None, "size": None, "nozzle": None, "bed": None, "message": None}


class PrinterError(Exception):
    """Its text is for the user, never with the key in it."""


def config_path():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "nightdrive", "forge.json")


def settings():
    """This machine's: {"octoprint": address, "library": folder, "quiet": "23:00-07:00" or "off"}. Each may be missing."""
    try:
        with open(config_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(**changes):
    data = {k: v for k, v in {**settings(), **changes}.items() if v}
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(path + ".tmp", path)


def address():
    return (os.environ.get("FORGE_OCTOPRINT_URL") or settings().get("octoprint") or "").rstrip("/")


def secret(*args, text=None):
    """secret-tool; None when it fails, is missing or the keyring waits for its password."""
    if not shutil.which("secret-tool"):
        return None
    try:
        r = subprocess.run(["secret-tool", *args], input=text, stdin=None if text is not None else subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=DEADLINE if text is None else 60)
    except subprocess.TimeoutExpired:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def given_key():
    """FORGE_OCTOPRINT_KEY, which goes only with FORGE_OCTOPRINT_URL: the tests' printer, without the keyring."""
    return os.environ.get("FORGE_OCTOPRINT_URL") and os.environ.get("FORGE_OCTOPRINT_KEY")


def key_for(url):
    return given_key() or secret("lookup", "service", KEYRING_SERVICE, "octoprint", url)


def store_key(url, key):
    if secret("store", "--label=Forge: OctoPrint", "service", KEYRING_SERVICE, "octoprint", url, text=key) is None:
        raise PrinterError("the key couldn't be saved in the keyring")


def driver():
    import octoprint
    url = address()
    if not url:
        raise PrinterError("no printer yet: nightforge printer http://ADDRESS")
    key = key_for(url)
    if not key:
        raise PrinterError("no API key for %s in the keyring: nightforge printer %s" % (url, url))
    return octoprint.OctoPrint(url, key)


def quiet_driver():
    """driver() for what runs by itself (the watch): PrinterError while the keyring is locked, as at an autologin start
    before the password, where reading the key would open gnome-keyring's own password prompt (#4590). What the user
    starts may ask."""
    if not given_key() and keyring_early():
        raise PrinterError("the login keyring is locked")
    return driver()


def keyring_early():
    """The kit's check in a process of its own, as it needs gi: without it (exit 1) the key is simply read."""
    return subprocess.run([sys.executable, "-I", KEYRING_CHECK, "--early"], stderr=subprocess.DEVNULL).returncode == 0


def status():
    """STATUS filled in, within DEADLINE: a name lookup has no timeout of its own, so it runs in a thread left behind."""
    if not address():
        return {**STATUS, "state": "unset"}
    found = {}

    def ask():
        try:
            found.update(driver().status())
        except PrinterError as e:
            found.update({**STATUS, "state": "error", "message": str(e)})
    t = threading.Thread(target=ask, daemon=True)
    t.start()
    t.join(DEADLINE)
    return dict(found) if not t.is_alive() else dict(STATUS)
