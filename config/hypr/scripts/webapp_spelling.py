"""Spell checking off in the web apps' browser profiles (#6366; used by webapp-browser).

Chromium has no Finnish dictionary (nor many another language's) and checks by the browser's language, so a web app
underlined every word of a text in another one. No command line switch turns it off (--disable-spell-checking, which
webapp-add used to give, is in no browser), only the profile's own setting, browser.enable_spellchecking.

It is written only where the profile has no such key: once the user picks on or off in the web app, the browser writes
the choice down, and it stays. The browser keeps its settings in memory and writes the whole file as it goes, so a
profile in use is left until its browser has quit (off_once_closed).
"""
import json, os, re, select, socket, subprocess, tempfile

UNIT = "nightdrive-webapp-spelling"


def running(prof):
    """The pid of the browser that has the profile open, 0 when none has. The profile's lock is a link to HOST-PID, left
    behind by a crash: then the pid is nobody's or another program's. Another machine's (or one from before this one's
    name changed) can't be looked at: -1, as the browser won't open the profile either. No lock is no proof: a browser
    that quits takes it away before it writes its settings for the last time, so its process is looked for too."""
    try:
        host, _, pid = os.readlink(prof + "/SingletonLock").rpartition("-")
    except OSError:
        host = pid = ""
    if pid.isdigit():
        if host != socket.gethostname():
            return -1
        if has_profile(pid, prof):
            return int(pid)
    return next((int(p) for p in os.listdir("/proc") if p.isdigit() and has_profile(p, prof)), 0)


def has_profile(pid, prof):
    """Whether it runs with this profile. Chromium writes its command line over with spaces between the arguments."""
    arg = re.escape(os.fsencode("--user-data-dir=" + prof))
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return bool(re.search(rb"(^|[\0 ])" + arg + rb"([\0 ]|$)", f.read()))
    except OSError:
        return False


def version(path):
    """What tells one writing of the file from the next: the browser replaces it with a new one."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return st.st_ino, st.st_mtime_ns, st.st_size


def turn_off(prof, new=True):
    """Written, or no need to. False when the profile is in use, or was a moment ago. new: a profile never opened gets
    the file."""
    path = prof + "/Default/Preferences"
    # Before the file is read: what a browser that quits between the two wrote would be lost under the older copy
    in_use, read = running(prof), version(path)
    try:
        with open(path, encoding="utf-8") as f:
            prefs = json.load(f)
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        if not new:
            return True
        prefs, mode = {}, 0o600
    except (OSError, ValueError):
        return True                 # unreadable: the browser's to sort out, never written over
    browser = prefs.setdefault("browser", {}) if isinstance(prefs, dict) else None
    if not isinstance(browser, dict) or "enable_spellchecking" in browser:
        return True
    if in_use:
        return False
    browser["enable_spellchecking"] = False
    if new:                         # else webapp-remove may be deleting the folder: not brought back
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".nightdrive-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(prefs, f, separators=(",", ":"))      # ASCII: a lone surrogate in a page's title stays as it was
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        if running(prof) or version(path) != read:          # opened, or written, meanwhile
            os.unlink(tmp)
            return False
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return True


def turn_off_all(profs):
    """The profiles still to do, as they are in use. One that can't be written doesn't keep the others from it."""
    left = []
    for prof in profs:
        try:
            if not turn_off(prof):
                left.append(prof)
        except OSError as e:
            print(f"Spell checking stays on in {prof}: {e.strerror}")
    return left


def off_once_closed(profs):
    """Waits for each profile's browser to quit and turns it off then: before the web app's next start."""
    waits = {}                      # a pidfd of the browser: its profile
    todo = list(profs)
    while todo or waits:
        again = []
        for prof in todo:
            pid = running(prof)
            try:
                if pid > 0:
                    waits[os.pidfd_open(pid)] = prof
                elif pid == 0 and not turn_off(prof, new=False):    # no new file: webapp-remove may have deleted it
                    again.append(prof)              # opened again just now
            except ProcessLookupError:
                again.append(prof)                  # quit between the two
            except OSError as e:
                print(f"Spell checking stays on in {prof}: {e.strerror}")
        todo = again
        if waits and not todo:
            for fd in select.select(list(waits), [], [])[0]:
                todo.append(waits.pop(fd))
                os.close(fd)


def wait_in_background(script):
    """off_once_closed in a unit of its own, as an update's terminal closes before the web apps do. One at a time: a
    second start is refused while the first waits. No user manager: the next login does it."""
    if not os.environ.get("XDG_RUNTIME_DIR"):
        return
    try:
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={UNIT}",
                        "--description=Nightdrive: spell checking off in web apps once they close",
                        "--", script, "spelling", "--wait"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass
