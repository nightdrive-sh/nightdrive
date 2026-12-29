"""Mail itself, run offscreen for writing_test.py (#4711) and acting_test.py (#4714): a copy of the app with a way in over IPC, a throwaway home
with two accounts and a notmuch database, an SMTP server on this machine, and stand-ins for the commands that would
reach the desktop. Nothing here sees the user's mail, bus, windows or Mail."""

import base64
import json
import os
import shutil
import signal
import socket
import ssl
import stat
import subprocess
import sys
import tempfile
import threading
import time
from email import message_from_bytes, policy
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))     # last: the kit has a drafts.py too
import waituntil  # noqa: E402

REPO = Path(os.environ.get("NIGHTMAIL_TEST_REPO") or Path(__file__).resolve().parents[3])

# Runs what a test asks in the app's own scope, as its keys and buttons would
DOOR = """
    IpcHandler { target: "test"; function js(code: string): string {
        try { const r = eval(Qt.atob(code)); return JSON.stringify({ v: r === undefined ? null : r }) }
        catch (e) { return JSON.stringify({ error: String(e) }) } } }
"""
# NAME.slow in the bin folder holds back `notmuch NAME` that many seconds
NOTMUCH = """#!/bin/bash
here=$(dirname "$0")
[[ -f $here/$1.slow ]] && sleep "$(<"$here/$1.slow")"
exec %s "$@"
"""


class Smtp(threading.Thread):
    """Takes mail over TLS. hold: seconds before it answers the message, gate: an Event it waits for besides (a test
    that answers once something has happened, not after a time a slow machine may not keep); refuse: says 554 to it."""
    def __init__(self, cert):
        super().__init__(daemon=True)
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(cert)
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.got, self.began, self.hold, self.refuse = [], 0, 0, False
        self.gate = None

    def run(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(conn,), daemon=True).start()

    def serve(self, conn):
        try:
            with conn, self.tls.wrap_socket(conn, server_side=True) as safe:
                self.talk(safe)
        except OSError:
            pass

    def talk(self, conn):
        f = conn.makefile("rwb")

        def say(line):
            f.write(line + b"\r\n")
            f.flush()
        say(b"220 test")
        rcpts = []
        for line in f:
            word = line.strip().upper()
            if word.startswith(b"EHLO"):
                say(b"250-test\r\n250 AUTH PLAIN")
            elif word.startswith(b"AUTH"):
                say(b"235 ok")
            elif word.startswith(b"RCPT"):
                rcpts.append(line.split(b"<")[1].split(b">")[0].decode())
                say(b"250 ok")
            elif word == b"DATA":
                say(b"354 go")
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    data += f.readline()
                self.began += 1
                time.sleep(self.hold)
                if self.gate:
                    self.gate.wait(120)
                if self.refuse:
                    say(b"554 no thanks")
                else:
                    self.got.append((message_from_bytes(data[:-5], policy=policy.default), rcpts))
                    say(b"250 ok")
            elif word == b"QUIT":
                say(b"221 bye")
                return
            else:
                say(b"250 ok")


class Mail:
    """One home, and the Mail started in it."""
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="nm-"))      # short: Quickshell's socket is under it
        self.home, self.bin = self.dir / "home", self.dir / "bin"
        self.run_dir = self.dir / "run"
        for d in (self.home, self.bin, self.run_dir):
            d.mkdir()
        self.run_dir.chmod(0o700)
        repo = self.dir / "repo"
        (repo / "plugins").mkdir(parents=True)
        shutil.copytree(REPO / "plugins/mail", repo / "plugins/mail", symlinks=True)
        shutil.copytree(REPO / "config/quickshell", repo / "config/quickshell", symlinks=True)
        shutil.copytree(REPO / "config/signals", repo / "config/signals", symlinks=True)     # lib/signal_emit.py sends through it
        # Offscreen has no layer shell, which the pictures in Claude's pane show big in (#5133): a stand-in, as draftapp.py's
        (repo / "config/quickshell/kit/AppImagePreview.qml").write_text(
            "import QtQuick\nItem { property var c; signal dismissed(); function open(l, i) {} }\n")
        (repo / "config/hypr/scripts").mkdir(parents=True)
        shutil.copy(REPO / "config/hypr/scripts/files_rules.py", repo / "config/hypr/scripts")     # lib/drafts.py, for discard
        self.app = repo / "plugins/mail/app"
        shell = (self.app / "shell.qml").read_text()
        end = shell.rindex("}")
        (self.app / "shell.qml").write_text(shell[:end] + DOOR + shell[end:])
        cert = self.dir / "cert.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost", "-keyout", cert, "-out", self.dir / "crt"],
                       check=True, capture_output=True)
        cert.write_text(cert.read_text() + (self.dir / "crt").read_text())
        self.smtp = Smtp(cert)
        self.smtp.start()
        self.root = self.home / "Mail"
        for acc in ("one", "two"):
            for folder in ("INBOX", "Drafts", "Sent"):
                for sub in ("cur", "new", "tmp"):
                    (self.root / acc / folder / sub).mkdir(parents=True)
        conf = self.home / ".config/nightmail"
        conf.mkdir(parents=True)
        (conf / "account.conf").write_text("".join(
            f"[account {a}]\nname = Me\naddress = {a}@example.org\nsmtp = localhost:{self.smtp.port}\npassword-cmd = echo x\n"
            f"sent = {a}/Sent\ndrafts = {a}/Drafts\nsignature = Me of {a}\n\n" for a in ("one", "two")))
        # Port 465 alone is TLS from the start: any other is STARTTLS, so the copy's compose.py takes the test's as 465
        comp = repo / "plugins/mail/lib/compose.py"
        comp.write_text(comp.read_text().replace("if port == 465:", f"if port in (465, {self.smtp.port}):"))
        (conf / "settings.json").write_text('{"account": "two"}')
        (self.home / ".notmuch-config").write_text(
            f"[database]\npath={self.root}\n[user]\nname=Me\nprimary_email=one@example.org\nother_email=two@example.org;\n"
            "[new]\ntags=inbox;unread;\n[search]\nexclude_tags=deleted;spam;\n")
        self.stub("notmuch", NOTMUCH % shutil.which("notmuch"))
        for name in ("systemctl", "hyprctl", "claude", "wl-paste", "wl-copy", "xdg-open", "secret-tool"):
            self.stub(name, "#!/bin/bash\nexit 1\n")
        self.stub("notify-send", f'#!/bin/bash\nprintf "%s\\n" "$*" >> {self.dir}/notices\n'
                                 f'[[ " $* " == *" --wait "* ]] && {{ sleep 1; cat {self.dir}/answer 2>/dev/null; }}\nexit 0\n')
        self.stub("zenity", f"#!/bin/bash\nsleep 1\ncat {self.dir}/picked\n")
        self.env = {k: v for k, v in os.environ.items() if k in ("LANG", "LC_ALL", "TERM")}
        self.env.update(HOME=str(self.home), XDG_RUNTIME_DIR=str(self.run_dir), QT_QPA_PLATFORM="offscreen", NO_COLOR="1",
                        NOTMUCH_CONFIG=str(self.home / ".notmuch-config"), SSL_CERT_FILE=str(self.dir / "crt"),
                        PATH=f"{self.bin}:/usr/local/bin:/usr/bin:/bin", QT_QUICK_BACKEND="software",
                        QS_NO_RELOAD_POPUP="1")    # offscreen has no layer for it, and Mail would answer no more
        self.notmuch("new", "--quiet")
        self.proc = None

    def stub(self, name, text):
        p = self.bin / name
        p.write_text(text)
        p.chmod(p.stat().st_mode | stat.S_IXUSR)

    def slow(self, command, seconds):
        (self.bin / f"{command}.slow").write_text(str(seconds))

    def quick(self):
        for p in self.bin.glob("*.slow"):
            p.unlink()

    def notmuch(self, *args, data=None):
        return subprocess.run(["notmuch", *args], env=self.env, check=True, capture_output=True, input=data).stdout

    def insert(self, folder, text, *tags):
        self.notmuch("insert", "--create-folder", f"--folder={folder}", *tags, data=text.encode())

    def start(self, compose_only=False):
        env = dict(self.env, NIGHTMAIL_COMPOSE_ONLY="1") if compose_only else self.env
        with open(self.dir / "log", "ab") as log:
            self.proc = subprocess.Popen(["qs", "-p", str(self.app)], env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        self.wait(lambda: self.alive() and self.ipc("test", "js", base64.b64encode(b"1").decode()).returncode == 0,
                  "Mail didn't start")
        if not compose_only:
            self.until("win.accounts.length === 2")

    def ipc(self, *args):
        return subprocess.run(["qs", "ipc", "-p", str(self.app), "call", *args], env=self.env, capture_output=True, text=True, timeout=20)

    def js(self, code):
        out = self.ipc("test", "js", base64.b64encode(code.encode()).decode())
        try:
            r = json.loads(out.stdout)
        except ValueError:
            raise AssertionError(f"{code}: {out.stdout}{out.stderr}") from None
        if "error" in r:
            raise AssertionError(f"{code}: {r['error']}")
        return r["v"]

    def nightmail(self, *args):
        return subprocess.run([self.app.parent / "bin/nightmail", *args], env=self.env, capture_output=True, text=True, timeout=60)

    def wait(self, test, what, seconds=waituntil.HANG):
        waituntil.until(test, what, seconds, said=self.tail)

    def until(self, code):
        """Mail in the middle of a reload doesn't answer, which is no failure yet."""
        def test():
            try:
                return self.js(code)
            except AssertionError as e:
                if "Not ready" in str(e) or "No running instances" in str(e):
                    return not self.alive()
                raise
        self.wait(test, f"never: {code}")

    def alive(self):
        """True while Mail runs; else fails at once, with how it ended. A Quickshell that crashes (SIGSEGV, as one built
        against another Qt may: its log warns so) writes nothing more to its log, and IPC only says "No running
        instances", which until() took for a reload's moment: the test waited to the end and blamed the condition
        (#5655)."""
        code = self.proc.poll() if self.proc else None
        if code is None:
            return True
        how = f"killed by {signal.Signals(-code).name}" if code < 0 else f"exited with {code}"
        raise AssertionError(f"Mail {how}\n{self.tail()}")

    def ended(self):
        self.wait(lambda: self.proc.poll() is not None, "Mail didn't quit")

    def tail(self):
        log = (self.dir / "log").read_text(errors="replace") if (self.dir / "log").exists() else ""
        return "\n".join(x for x in log.split("\n") if "Qt.atob" not in x)[-3000:]        # the door's own

    @staticmethod
    def parse(path):
        return message_from_bytes(path.read_bytes(), policy=policy.default)

    def read(self, *boxes):
        """The messages in these folders (two/Drafts), as (folder, message), all as they were at one moment. notmuch
        renames a file under the reader (insert puts it in new/ and then in cur/ with its flags, and reading a message
        changes them): one listed is then not there to read, or is in neither folder's list, though it was never gone.
        So a file that has moved, or a list that is another afterwards, has them all read again (#6277)."""
        def listed():
            return [(box, p) for box in boxes for sub in ("cur", "new") if (self.root / box / sub).is_dir()
                    for p in sorted((self.root / box / sub).iterdir())]

        def look():
            files = listed()
            try:
                got = [(box, self.parse(p)) for box, p in files]
            except FileNotFoundError:
                return None
            return (got,) if listed() == files else None       # in a tuple: no messages is an answer too
        return waituntil.until(look, f"{', '.join(boxes)} at rest", every=0)[0]

    def mail(self, folder):
        """The messages in a folder of either account, as (account, message)."""
        return [(box.split("/")[0], m) for box, m in self.read(f"one/{folder}", f"two/{folder}")]

    def bodies(self, folder):
        return [m.get_body(("plain",)).get_content() for _, m in self.mail(folder)]

    def notices(self):
        return (self.dir / "notices").read_text() if (self.dir / "notices").exists() else ""

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        if self.smtp:
            self.smtp.sock.close()
        shutil.rmtree(self.dir, ignore_errors=True)
