"""The soak's container as the host sees it: started, frozen and thawed, its network cut, put to sleep, and asked for
cycles (inside.py). Everything here acts inside the container, by its name: nothing of the host's sleeps or goes offline."""
import json
import os
import queue
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

ID = "soak"
NAME = f"nightdrive-sandbox-{ID}"
START_S = 300           # s for a container to start, its image built already
SLEEP_S = 30            # s for the container to get to sleep (its inhibitors, the lock) and to answer after it
BACK_S = 5              # s after a wake that a network cut for the sleep comes back, as Wi-Fi does


class Broken(Exception):
    """The container or what runs in it has stopped answering: a new one is needed."""


def podman(*args, timeout=30):
    try:
        r = subprocess.run(["podman", *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Broken(f"podman {args[0]} doesn't end in {timeout} s") from None
    return r


def mounted():
    """The checkout the container of this name runs; "" without one. Another session's may have the name (a worktree
    dotfiles-soak): that one is never touched."""
    r = podman("container", "inspect", "-f", '{{range .Mounts}}{{if eq .Destination "/home/nd/nightdrive"}}{{.Source}}{{end}}{{end}}', NAME)
    return r.stdout.strip() if r.returncode == 0 else ""


def remove(code):
    """Removes the soak's container, and only that; whatever it takes, as this is the last there is to do."""
    code = Path(code).resolve()         # as the sandbox script mounts it: ~/.cache may be a link
    try:
        if mounted() != str(code):
            return
        subprocess.run([str(Path(code) / "config/sandbox/sandbox"), "--name", ID, "down"], capture_output=True, timeout=60,
                       stdin=subprocess.DEVNULL)
    except (Broken, OSError, subprocess.TimeoutExpired):
        pass
    try:
        if mounted() == str(code):
            podman("rm", "-f", "-t", "0", NAME)
    except Broken:
        pass


class Box:
    def __init__(self, code, state, turns):
        """code: the checkout it runs; state: its folder (sandbox's $state); turns: the GPU's (soak.Turns)."""
        self.code, self.state, self.turns = Path(code), Path(state), turns
        self.p, self.lines, self.frozen = None, None, False
        self.ids = {}           # every container of this run: when it was told to end (None: not yet), for its core dumps
        self.mark = self.state / "down"
        self.mark.unlink(missing_ok=True)

    # Its life

    def sandbox(self, *args):
        return [str(self.code / "config/sandbox/sandbox"), "--name", ID, *args]

    def up(self):
        # A group of its own, which ends whole when the run is stopped here: a `podman run` left on its own would still make
        # the container after everything has been tidied up
        p = subprocess.Popen(self.sandbox("_soak_up"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            said = p.communicate(timeout=START_S)[0]
        except BaseException as e:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            if isinstance(e, subprocess.TimeoutExpired):
                raise Broken(f"the container didn't start in {START_S} s") from None
            raise
        r = podman("container", "inspect", "-f", "{{.Id}}", NAME)
        if r.returncode == 0 and r.stdout.strip():      # one that didn't start whole too: it may have crashed
            self.ids[r.stdout.strip()] = None
        if p.returncode:
            raise Broken("the container didn't start: " + "\n".join(said.strip().splitlines()[-15:]))
        self.frozen = False
        try:
            self.root("hub")
        except RuntimeError as e:
            raise Broken(str(e)) from None
        self.p = subprocess.Popen(
            ["podman", "exec", "-i", "-u", "nd", "-e", "HOME=/home/nd", NAME, "/home/nd/nightdrive/config/sandbox/inside", "exec",
             "python3", "-I", "/home/nd/nightdrive/config/sandbox/soak/inside.py"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(self.state / "soak-inside.log", "a"), text=True)
        self.lines = queue.Queue()
        threading.Thread(target=self.read, args=(self.p, self.lines), daemon=True).start()

    @staticmethod
    def read(p, lines):
        for line in p.stdout:
            lines.put(line)
        lines.put(None)

    def down(self):
        if self.p:
            self.p.kill()
            self.p.wait()
            try:
                self.p.stdin.close()
            except OSError:         # what it didn't get to read
                pass
            self.p = None
        for cid, ended in self.ids.items():
            self.ids[cid] = ended or time.time()
        remove(self.code)
        self.mark.unlink(missing_ok=True)       # this run's own, not somebody's

    def removed(self):
        """Somebody's `sandbox down` has begun or is done: it leaves its mark before it begins. Then the soak ends, rather
        than start another container behind their back."""
        return self.mark.exists()

    def there(self):
        if self.removed():
            return False
        try:
            return podman("container", "exists", NAME).returncode == 0
        except Broken:
            return True             # Podman is slow, which says nothing of it

    def freeze(self):
        if not self.frozen:
            r = podman("pause", NAME)
            if r.returncode:
                raise Broken(f"can't be frozen: {r.stderr.strip()}")
            self.frozen = True

    def thaw(self):
        if self.frozen:
            r = podman("unpause", NAME)
            if r.returncode:
                raise Broken(f"can't be thawed: {r.stderr.strip()}")
            self.frozen = False
        (self.state / "used").touch()       # for room.py: it isn't idle

    # Its cycles

    def say(self, **msg):
        try:
            self.p.stdin.write(json.dumps(msg) + "\n")
            self.p.stdin.flush()
        except OSError:
            raise Broken("the soak's program in the container has ended") from None

    def run(self, limit, **want):
        """Asks for a cycle and yields what it tells until it is done, doing what it asks of the host meanwhile. limit:
        seconds without a word from it, the time it is asleep aside."""
        self.say(**want)
        while True:
            try:
                line = self.lines.get(timeout=limit)
            except queue.Empty:
                raise Broken(f"no word from the container in {limit} s") from None
            if line is None:
                raise Broken("the soak's program in the container has ended")
            msg = json.loads(line)
            if msg["say"] == "ask":
                self.say(**self.do(msg))
                continue
            yield msg
            if msg["say"] == ("ready" if want["do"] == "prepare" else "done"):
                return

    def do(self, msg):
        try:
            if msg["what"] == "sleep":
                self.sleep(msg["seconds"], msg.get("cut"))
            else:
                self.root(msg["what"])
            return {"ok": True}
        except RuntimeError as e:
            return {"error": str(e)}

    def root(self, what):
        r = podman("exec", "--privileged", "-u", "0", NAME, "/home/nd/nightdrive/config/sandbox/soak/root", what, timeout=60)
        if r.returncode:
            raise RuntimeError(f"root {what}: {(r.stderr or r.stdout).strip()[-300:]}")

    def sleep(self, seconds, cut=False):
        """logind's whole suspend; at the point where the machine would stop, the container is frozen instead (asleep)."""
        asleep = self.state / "power/asleep"
        asleep.unlink(missing_ok=True)
        if cut:
            self.root("cut")
        # Not a finally: a run that is stopped here ends with the container as it is, frozen, and mends nothing first
        def wake():
            asleep.unlink(missing_ok=True)
            self.thaw()
            if cut:
                time.sleep(BACK_S)
                self.root("mend")
        try:
            self.root("sleep")
            end = time.monotonic() + SLEEP_S
            while not asleep.exists():
                if time.monotonic() > end:
                    raise RuntimeError(f"it didn't get to sleep in {SLEEP_S} s")
                time.sleep(0.02)
        except RuntimeError:
            wake()
            raise
        self.freeze()
        # Others may use the GPU while this one sleeps
        self.turns.give()
        time.sleep(seconds)
        self.turns.take(load=False, need=0)
        wake()


def copy_code(repo, to):
    """The checkout as it is now, for the container to run: over hours the real one changes (a task lands), and the desktop
    in the container would reload in the middle of a cycle. Tracked files and new ones, not the ignored."""
    to = Path(to)
    if to.exists():
        shutil.rmtree(to)
    to.mkdir(parents=True)
    files = subprocess.run(["git", "-C", str(repo), "ls-files", "-zco", "--exclude-standard"], capture_output=True, check=True).stdout
    have = b"\0".join(f for f in files.split(b"\0") if f and os.path.lexists(os.path.join(os.fsencode(str(repo)), f)))
    tar = subprocess.Popen(["tar", "-C", str(repo), "--null", "-T", "-", "-cf", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    out = subprocess.Popen(["tar", "-C", str(to), "-xf", "-"], stdin=tar.stdout)
    tar.stdout.close()
    tar.stdin.write(have)
    tar.stdin.close()
    if tar.wait() or out.wait():
        raise RuntimeError(f"copying {repo} to {to} failed")
