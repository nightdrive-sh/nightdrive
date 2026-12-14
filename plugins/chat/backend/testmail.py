"""A mail sink for testnet.py (#5158): an SMTP server on loopback that keeps what it is sent, so a test can read the
code a network mails when a nickname is reserved. Only what Ergo's sender says: EHLO/HELO, MAIL, RCPT, DATA, QUIT."""

import os
import socket
import threading


class MailSink:
    def __init__(self, spool=None):
        self.spool = spool          # testnet.py alone: each mail also a file there, for a trial by hand
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.mails = []             # [{"to": [...], "body": str}]
        self.got = threading.Condition()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._one, args=(conn,), daemon=True).start()

    def _one(self, conn):
        f = conn.makefile("rb")

        def say(line):
            conn.sendall(line.encode() + b"\r\n")
        try:
            say("220 mail.test ESMTP")
            to, body = [], None
            for raw in f:
                line = raw.decode(errors="replace").rstrip("\r\n")
                verb = line[:4].upper()
                if body is not None:
                    if line == ".":
                        with self.got:
                            self.mails.append({"to": to, "body": "\n".join(body)})
                            self.got.notify_all()
                            if self.spool:
                                os.makedirs(self.spool, exist_ok=True)
                                with open(os.path.join(self.spool, f"{len(self.mails)}.eml"), "w") as m:
                                    m.write("\n".join(body) + "\n")
                        to, body = [], None
                        say("250 kept")
                    else:
                        body.append(line[1:] if line.startswith("..") else line)
                elif verb == "EHLO":
                    say("250 mail.test")
                elif verb == "HELO":
                    say("250 mail.test")
                elif verb == "RCPT":
                    to.append(line.split(":", 1)[-1].strip(" <>"))
                    say("250 ok")
                elif verb == "DATA":
                    body = []
                    say("354 go on")
                elif verb == "QUIT":
                    say("221 bye")
                    return
                else:
                    say("250 ok")
        except OSError:
            pass
        finally:
            conn.close()

    def wait(self, to, timeout=15):
        """The latest mail to an address, waited for."""
        with self.got:
            self.got.wait_for(lambda: any(to in m["to"] for m in self.mails), timeout)
            found = [m for m in self.mails if to in m["to"]]
        if not found:
            raise AssertionError(f"no mail to {to}")
        return found[-1]["body"]

    def close(self):
        self.sock.close()
