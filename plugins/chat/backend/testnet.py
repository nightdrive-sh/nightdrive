#!/usr/bin/env python3
"""Two IRC networks and a soju in front of them, in a temporary folder, for Chat's tests and trials (#5148).

Each network is an Ergo server on 127.0.0.1 (plaintext, loopback only); soju listens on a Unix socket there and keeps
its database beside it. Nothing stays: stop() ends the three and removes the folder.

The programs are found in $CHAT_BIN, then ~/.cache/nightdrive/chat/bin, then PATH (build them with build-poc.sh).
Run alone it starts them and waits, printing what a client needs:  testnet.py [--keep DIR]
(with --keep, what TestA mails, a nickname's code, is also DIR/mail/N.eml)
"""

import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from testmail import MailSink

CACHE_BIN = os.path.expanduser("~/.cache/nightdrive/chat/bin")
USER, PASSWORD = "tester", "testpass"


def find(name):
    for d in (os.environ.get("CHAT_BIN", ""), CACHE_BIN):
        p = os.path.join(d, name)
        if d and os.access(p, os.X_OK):
            return p
    return shutil.which(name)


def available():
    """Why the test net can't run here, or '' when it can."""
    missing = [n for n in ("ergo", "soju", "sojuctl") if not find(n)]
    return f"no {', '.join(missing)} (plugins/chat/backend/build-poc.sh builds them)" if missing else ""


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait(cond, what, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.05)
    raise RuntimeError(f"{what} didn't start")


def _port_open(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


# The parts of Ergo's own config that matter here; the rest is its defaults (ergo prints them with `ergo defaultconfig`).
ERGO_CONF = """\
network:
    name: {name}
server:
    name: {host}
    listeners:
        "127.0.0.1:{port}":
    casemapping: "ascii"
    enforce-utf8: true
    lookup-hostnames: false
    max-sendq: 96k
    ip-limits:
        count: false
        throttle: false
    relaymsg:
        enabled: false
accounts:
    authentication-enabled: true
    registration:
        enabled: true
        allow-before-connect: true
        bcrypt-cost: 4
        email-verification:
            enabled: {mail}
            sender: "services@{host}"
            require-tls: false
            helo-domain: "{host}"
            mta:
                server: 127.0.0.1
                port: {mailport}
            timeout: 10s
    multiclient:
        enabled: true
        allowed-by-default: true
    nick-reservation:
        enabled: true
        method: strict
channels:
    default-modes: +nt
    registration:
        enabled: true
datastore:
    path: {dir}/ircd.db
    autoupgrade: true
limits:
    nicklen: 32
    identlen: 20
    channellen: 64
    awaylen: 390
    kicklen: 390
    topiclen: 390
    monitor-entries: 100
    whowas-entries: 100
    chan-list-modes: 60
    registration-messages: 1024
    multiline:
        max-bytes: 4096
        max-lines: 100
history:
    enabled: true
    channel-length: 2048
    client-length: 256
    autoresize-window: 3d
    autoreplay-on-join: 0
    chathistory-maxmessages: 100
    znc-maxmessages: 2048
    restrictions:
        expire-time: 1w
        query-cutoff: none
    persistent:
        enabled: false
lock-file: "{dir}/ircd.lock"
"""


class TestNet:
    def __init__(self, keep=None):
        self.dir = keep or tempfile.mkdtemp(prefix="chat-testnet-")
        self.owned = not keep       # a folder given with --keep stays, with whatever else it holds
        os.makedirs(self.dir, exist_ok=True)
        self.procs = []
        self.logs = []
        self.ports = {}
        self.sock = os.path.join(self.dir, "soju", "irc.sock")
        self.addr = "unix:" + self.sock
        self.user, self.password = USER, PASSWORD
        self.mail = None            # TestA mails a code when a nickname is reserved (#5158); TestB asks none
        # soju over TLS too, as the Hub's is reached (#5164): tls:localhost:PORT, its certificate in cert (made here,
        # for localhost: a client trusts it with SSL_CERT_FILE=cert)
        self.tls_port, self.cert = None, os.path.join(self.dir, "soju", "cert.pem")

    def start(self):
        try:
            self.mail = MailSink(None if self.owned else os.path.join(self.dir, "mail"))
            for name in ("TestA", "TestB"):
                self._ergo(name)
            self._soju()
        except Exception:
            self.stop()
            raise
        return self

    def _ergo(self, name):
        d = os.path.join(self.dir, name)
        os.makedirs(d, exist_ok=True)
        port = _free_port()
        conf = os.path.join(d, "ircd.yaml")
        with open(conf, "w") as f:
            f.write(ERGO_CONF.format(name=name, host=name.lower() + ".test", port=port, dir=d,
                                     mail="true" if name == "TestA" else "false", mailport=self.mail.port))
        subprocess.run([find("ergo"), "initdb", "--conf", conf, "--quiet"], cwd=d, check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(subprocess.Popen([find("ergo"), "run", "--conf", conf], cwd=d,
                                           stdout=self._log(d), stderr=subprocess.STDOUT))
        _wait(lambda: _port_open(port), name)
        self.ports[name] = port

    def _soju(self):
        d = os.path.join(self.dir, "soju")
        os.makedirs(d, exist_ok=True)
        conf = os.path.join(d, "config")
        tls = ""
        if shutil.which("openssl"):
            key = os.path.join(d, "key.pem")
            subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                            "-nodes", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost", "-days", "2",
                            "-keyout", key, "-out", self.cert], check=True, capture_output=True)
            self.tls_port = _free_port()
            tls = f"listen ircs://127.0.0.1:{self.tls_port}\ntls {self.cert} {key}\n"
        with open(conf, "w") as f:
            f.write(f"listen unix://{self.sock}\nlisten unix+admin://{d}/admin.sock\nhostname soju.test\n"
                    f"db sqlite3 {d}/soju.db\nmessage-store db\n" + tls)
        self.procs.append(subprocess.Popen([find("soju"), "-config", conf], cwd=d,
                                           stdout=self._log(d), stderr=subprocess.STDOUT))
        _wait(lambda: os.path.exists(self.sock), "soju")
        # sojuctl asks the running soju over its admin socket
        _wait(lambda: os.path.exists(os.path.join(d, "admin.sock")), "soju's admin socket")
        subprocess.run([find("sojuctl"), "-config", conf, "user", "create", "-username", self.user,
                        "-password", self.password], check=True, capture_output=True)

    def add_user(self, name, password=PASSWORD):
        """Another soju user: a client with networks of its own, as a new person's first start has (#5158)."""
        conf = os.path.join(self.dir, "soju", "config")
        subprocess.run([find("sojuctl"), "-config", conf, "user", "create", "-username", name, "-password", password],
                       check=True, capture_output=True)
        return name

    def _log(self, d):
        f = open(os.path.join(d, "log"), "w")
        self.logs.append(f)
        return f

    def network(self, name):
        """host and port of a test network, as soju's ADDNETWORK wants them."""
        return {"name": name, "host": "127.0.0.1", "port": str(self.ports[name]), "tls": "0"}

    def rss_kib(self):
        """Resident memory of soju, in KiB (from /proc)."""
        pid = self.procs[-1].pid
        with open(f"/proc/{pid}/status") as f:
            return int(re.search(r"VmRSS:\s+(\d+)", f.read()).group(1))

    def stop(self):
        for p in self.procs:
            p.terminate()
        for p in self.procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        self.procs = []
        for f in self.logs:
            f.close()
        self.logs = []
        if self.mail:
            self.mail.close()
            self.mail = None
        if self.owned:
            shutil.rmtree(self.dir, ignore_errors=True)


def direct(port, nick, realname=None):
    """A plain client straight to a test network, as someone else on it: the other side of a conversation. Its realname
    is the nick unless given (#5220)."""
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.sendall(f"NICK {nick}\r\nUSER {nick} 0 * :{realname or nick}\r\n".encode())
    buf = b""
    while b" 376 " not in buf and b" 422 " not in buf:
        data = s.recv(65536)
        if not data:
            raise RuntimeError("closed")
        buf += data
    return s


if __name__ == "__main__":
    why = available()
    if why:
        sys.exit(why)
    keep = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == "--keep" else None
    net = TestNet(keep).start()
    print(f"soju: {net.addr}  user {net.user} / {net.password}")
    for n, p in net.ports.items():
        print(f"{n}: 127.0.0.1:{p}")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        net.stop()
