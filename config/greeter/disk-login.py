"""An encrypted disk opened at boot with the login password: the first lock of an autologin start isn't needed (#6178).

Run as root by nightdrive-disk-login.service, once per boot, just before greetd (both installed by install.sh). What
unlocks the disk leaves the password it was opened with in root's kernel keyring for 150 s (systemd's
systemd-cryptsetup, and Aurora's own initramfs the same way). greetd's autologin never authenticates, so its PAM service
couldn't use it: this does, with a service of its own (nightdrive-disk.pam). The password stays inside PAM's modules in
this root process; the session is only told the answer:

  PENDING  (/run, root's)         there is a password to try. Without it hypr/scripts/boot-lock locks at once
  ASK      (the user's runtime)   boot-lock: the session is up and its keyring daemon ready for the password
  OPEN     (the user's runtime)   the password was the user's: no first lock. boot-lock takes the file away as it uses it

OPEN counts only while PENDING is there, and that goes a moment after the answer: a Hyprland that crashes and starts
again (start-hyprland, with the same environment) finds neither, and locks. Whatever goes wrong here, the session locks
as it always has. Later locks, and a login after logging out, never come this way.
"""
import contextlib
import ctypes
import os
import pwd
import re
import socket
import subprocess
import sys
import time

CONFIG = "/etc/greetd/config.toml"
PENDING = "/run/nightdrive-disk-login"
RUNTIME = "/run/user"
ASK, OPEN = "nightdrive-disk-ask", "nightdrive-disk-open"
SERVICE = "nightdrive-disk"
TOUCHID_SERVICE = "nightdrive-disk-touchid"
TOUCHID_BOOT = "aurora-touchid-boot.service"
# A passphrase, and the PIN of a LUKS2 token (Aurora's Secure Enclave asks the login password as one): as in the PAM file
KEYS = (b"cryptsetup", b"luks2-pin")
SESSION_S = 120    # for the session to come up; the password itself expires 150 s after it was typed
TAKEN_S = 10       # for boot-lock to take the answer (it waits 6 s for it)
TOUCHID_S = 90     # for the Secure Enclave, up to a minute after the boot; the password lasts longer
PAM_SUCCESS, PAM_CONV_ERR = 0, 19


def autologin_user(path=CONFIG):
    """[initial_session]'s user (switch.sh autologin writes it, one line per value), None without an autologin"""
    section = None
    with contextlib.suppress(OSError), open(path, encoding="utf-8") as f:
        for line in f:
            if m := re.match(r"\s*\[(\w+)\]", line):
                section = m[1]
            elif section == "initial_session" and (m := re.match(r'\s*user\s*=\s*"([^"]+)"', line)):
                return m[1]
    return None


class Keys:
    """The disk's passwords in root's keyring, by key only: never read here"""
    def __init__(self):
        self.lib = ctypes.CDLL("libkeyutils.so.1", use_errno=True)
        self.lib.request_key.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int32]
        self.lib.request_key.restype = ctypes.c_int32
        self.lib.keyctl_invalidate.argtypes = [ctypes.c_int32]
        self.lib.keyctl_invalidate.restype = ctypes.c_long

    def find(self):
        return [k for k in (self.lib.request_key(b"user", name, None, 0) for name in KEYS) if k > 0]

    def forget(self):
        """Gone at once. Not revoked: a revoked key stays for five minutes, and systemd then fails to ask for another
        encrypted volume's password ("Key has been revoked")"""
        for key in self.find():
            self.lib.keyctl_invalidate(key)


class Message(ctypes.Structure):
    _fields_ = [("style", ctypes.c_int), ("text", ctypes.c_char_p)]


CONV = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.POINTER(Message)),
                        ctypes.c_void_p, ctypes.c_void_p)


class Conversation(ctypes.Structure):
    _fields_ = [("conv", CONV), ("data", ctypes.c_void_p)]


def authenticate(user, runtime, service=SERVICE):
    """Whether the disk's password is the user's. PAM asks nobody: a module left without a password fails"""
    pam = ctypes.CDLL("libpam.so.0")
    pam.pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(Conversation),
                              ctypes.POINTER(ctypes.c_void_p)]
    pam.pam_putenv.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    pam.pam_authenticate.argtypes = pam.pam_end.argtypes = [ctypes.c_void_p, ctypes.c_int]
    conv = Conversation(CONV(lambda *_: PAM_CONV_ERR), None)
    handle = ctypes.c_void_p()
    if pam.pam_start(service.encode(), user.encode(), ctypes.byref(conv), ctypes.byref(handle)) != PAM_SUCCESS:
        return False
    # Where pam_gnome_keyring finds the session's keyring daemon
    pam.pam_putenv(handle, b"XDG_RUNTIME_DIR=" + os.fsencode(runtime))
    result = pam.pam_authenticate(handle, 0)
    pam.pam_end(handle, result)
    return result == PAM_SUCCESS


@contextlib.contextmanager
def as_user(entry):
    """The user's runtime folder is written as the user, so that nothing put there can lead root elsewhere"""
    uid, gid, groups = os.geteuid(), os.getegid(), os.getgroups()
    if uid == 0:
        os.setgroups([])
        os.setegid(entry.pw_gid)
        os.seteuid(entry.pw_uid)
    try:
        yield
    finally:
        if uid == 0:
            os.seteuid(uid)
            os.setegid(gid)
            os.setgroups(groups)


def until(there, seconds, step=0.05):
    """Whether it came true within that time"""
    end = time.monotonic() + seconds
    while not there():
        if time.monotonic() >= end:
            return False
        time.sleep(step)
    return True


def ready():
    """Lets greetd start (Type=notify)"""
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect("\0" + address[1:] if address[0] == "@" else address)
            s.send(b"READY=1")


def touchid_waits():
    """Whether Aurora's boot step for Touch ID is still to come; None where there's none"""
    out = subprocess.run(["systemctl", "show", TOUCHID_BOOT, "-p", "LoadState", "-p", "ActiveState", "-p", "Job"],
                         capture_output=True, text=True, timeout=10, check=False).stdout
    unit = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    if unit.get("LoadState") != "loaded":
        return None
    return unit.get("ActiveState") == "activating" or unit.get("Job", "") not in ("", "0")


def arm_touchid(entry, check=authenticate, waits=touchid_waits):
    """Touch ID works after a boot once a password has been given, but Aurora's boot step sets that wait only when the
    Secure Enclave is up, which may be after the session: a password given before it is lost, so this comes after it"""
    if waits() is None:
        return
    if until(lambda: not waits(), TOUCHID_S, 0.5):
        check(entry.pw_name, os.path.join(RUNTIME, str(entry.pw_uid)), TOUCHID_SERVICE)


def boot(entry, keys, check=authenticate, notify=ready, waits=touchid_waits):
    """One boot: the session first, then Touch ID, and the password is forgotten; what is left of its 150 s is no use"""
    try:
        opened, said = run(entry, keys, check, notify)
        print(said, flush=True)
        if opened:
            arm_touchid(entry, check, waits)
    finally:
        keys.forget()


def run(entry, keys, check=authenticate, notify=ready):
    """The session's part: whether the password was the user's, and what came of it in a line for the journal"""
    if entry is None or not keys.find():
        notify()
        return False, "no password from the disk's unlock: the session starts locked"
    runtime = os.path.join(RUNTIME, str(entry.pw_uid))
    ask, answer = os.path.join(runtime, ASK), os.path.join(runtime, OPEN)
    try:
        with open(PENDING, "w", encoding="utf-8"):
            pass
        os.chmod(PENDING, 0o644)
        notify()
        if not until(lambda: os.path.lexists(ask), SESSION_S):
            return False, "the session didn't ask: it starts locked"
        if not check(entry.pw_name, runtime):
            return False, "the disk's password isn't the login password: the session starts locked"
        with as_user(entry):
            os.close(os.open(answer, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600))
        if not until(lambda: not os.path.lexists(answer), TAKEN_S):
            return True, "the session didn't take the answer: it starts locked"
        return True, "opened with the disk's password: no first lock"
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(PENDING)


def main():
    name = autologin_user()
    try:
        entry = pwd.getpwnam(name) if name else None
    except KeyError:
        entry = None
    boot(entry, Keys())


if __name__ == "__main__":
    sys.exit(main())
