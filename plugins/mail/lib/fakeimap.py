#!/usr/bin/env python3
"""A tiny IMAP server for the tests (folder_delete_test.py): enough of RFC 3501 for folders.py's connection, LIST,
EXAMINE, FETCH of a few header fields, DELETE and RENAME, plain text on 127.0.0.1. Not a module the plugin runs.

    server = FakeImap({"INBOX": [], "Offers": ["n1@shop.fi"]})    names as the server has them (modified UTF-7)
    (a message is its Message-ID, or its whole header when that has a colon and a space: "Subject: Hi\\r\\n")
    server.port, server.boxes, server.log (each command's words, e.g. ["DELETE", "Offers"]); server.close()
"""

import re
import socket
import threading

DELIM = "/"
WORD = re.compile(r'"((?:[^"\\]|\\.)*)"|(\S+)')


def words(line):
    return [re.sub(r"\\(.)", r"\1", q) if q or not b else b for q, b in WORD.findall(line)]


def matches(pattern, name):
    rx = "".join(".*" if c == "*" else f"[^{DELIM}]*" if c == "%" else re.escape(c) for c in pattern)
    return re.fullmatch(rx, name) is not None


class FakeImap:
    def __init__(self, boxes):
        self.boxes = {k: list(v) for k, v in boxes.items()}
        self.log = []
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)      # close() alone leaves a blocked accept() listening
        except OSError:
            pass
        self.sock.close()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.session, args=(conn,), daemon=True).start()

    def session(self, conn):
        f = conn.makefile("rwb")
        say = lambda text: (f.write(text.encode() + b"\r\n"), f.flush())     # noqa: E731
        say("* OK fake IMAP ready")
        selected = None
        for raw in f:
            line = raw.decode().rstrip("\r\n")
            tag, _, rest = line.partition(" ")
            w = words(rest)
            cmd, args = (w[0].upper(), w[1:]) if w else ("", [])
            self.log.append([cmd, *args])
            if cmd == "CAPABILITY":
                say("* CAPABILITY IMAP4rev1")
            elif cmd == "LOGOUT":
                say("* BYE")
                say(f"{tag} OK bye")
                break
            elif cmd == "LIST":
                for name in self.boxes:
                    if matches(args[1], name):
                        kids = any(n.startswith(name + DELIM) for n in self.boxes)
                        say(f'* LIST (\\Has{"" if kids else "No"}Children) "{DELIM}" "{name}"')
            elif cmd in ("SELECT", "EXAMINE"):
                if args[0] not in self.boxes:
                    say(f"{tag} NO no such folder")
                    continue
                selected = args[0]
                say(f"* {len(self.boxes[selected])} EXISTS")
            elif cmd == "FETCH":
                for i, mid in enumerate(self.boxes.get(selected, []), 1):
                    head = (mid if ": " in mid else f"Message-ID: <{mid}>\r\n") + "\r\n"
                    say(f"* {i} FETCH (FLAGS () BODY[HEADER.FIELDS (MESSAGE-ID DATE FROM SUBJECT)] {{{len(head)}}}")
                    f.write(head.encode())
                    say(")")
            elif cmd == "DELETE":
                if args[0] not in self.boxes:
                    say(f"{tag} NO no such folder")
                    continue
                del self.boxes[args[0]]
            elif cmd == "RENAME":
                self.boxes[args[1]] = self.boxes.pop(args[0])
            elif cmd not in ("LOGIN", "NOOP"):
                say(f"{tag} BAD unknown")
                continue
            say(f"{tag} OK done")
        conn.close()
