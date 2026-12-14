"""What the clipboard's tests share (guestclip_test.py, guesttake_test.py): a guest agent that isn't one."""
import base64
import json
import socket
import threading


def info(*enabled, disabled=()):
    return {"supported_commands": [{"name": n, "enabled": True} for n in enabled]
            + [{"name": n, "enabled": False} for n in disabled]}


EXEC = ("guest-exec", "guest-exec-status")
FILE = ("guest-file-open", "guest-file-read", "guest-file-write", "guest-file-close")


class FakeAgent(threading.Thread):
    """qemu-ga's side of qga.sock, a connection at a time: answers guest-sync, guest-info (with `allowed`), the file
    commands (on `files`, path to bytes) and guest-exec (with `exitcode` and `output`), and keeps what came, so a test
    can look. `on_open` is called with a file's path and mode before it opens, for a guest that writes meanwhile"""
    def __init__(self, path, allowed, exitcode=0, output=b""):
        super().__init__(daemon=True)
        self.srv = socket.socket(socket.AF_UNIX)
        self.srv.bind(path)
        self.srv.listen(4)
        self.allowed, self.exitcode, self.output = allowed, exitcode, output
        self.calls, self.files, self.stdin, self.handle = [], {}, None, None
        self.on_open = lambda path, mode: None

    def run(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            f = conn.makefile("rw")
            for line in f:
                msg = json.loads(line)
                self.calls.append(msg["execute"])
                f.write(json.dumps(self.reply(msg["execute"], msg.get("arguments", {}))) + "\n")
                f.flush()
            conn.close()

    def reply(self, cmd, args):
        ret = {}
        if cmd == "guest-sync":
            ret = args["id"]
        elif cmd == "guest-info":
            ret = info(*self.allowed)
        elif cmd == "guest-file-open":
            path = args["path"]
            self.on_open(path, args["mode"])
            if args["mode"] == "w":
                self.files[path] = b""
            elif path not in self.files:
                return {"error": {"class": "GenericError", "desc": f"failed to open file '{path}'"}}
            self.handle, ret = path, 7
        elif cmd == "guest-file-read":
            data = self.files[self.handle]
            ret = {"count": len(data), "buf-b64": base64.b64encode(data).decode(), "eof": True}
        elif cmd == "guest-file-write":
            self.files[self.handle] += base64.b64decode(args["buf-b64"])
        elif cmd == "guest-exec":
            self.stdin, self.argv, ret = base64.b64decode(args["input-data"]), args["arg"], {"pid": 42}
        elif cmd == "guest-exec-status":
            ret = {"exited": True, "exitcode": self.exitcode, "out-data": base64.b64encode(self.output).decode()}
        return {"return": ret}
