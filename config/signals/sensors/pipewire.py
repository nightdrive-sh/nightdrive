#!/usr/bin/python3 -I
"""The microphone and the camera in use on the signal bus (Dashboard #3747 › Luettelo, #3768):
nightdrive-signals-pipewire.service runs it.

  pipewire.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given: the tests' and a worktree's own)
  pipewire.py --print         no bus: prints who uses the microphone and the camera now, as JSON, and exits

It follows `pw-dump --monitor`: PipeWire's whole graph once, then each change as it happens, never polling. Who
counts as using the microphone or the camera is pw_users.py's; mic-camera.json has the signals' data. When PipeWire
restarts, pw-dump ends: it starts again RETRY_S later, and an app whose stream went with it is sent as off.
Sending never waits (a datagram), and a bus that isn't running loses an event; a
state goes again once it is back (sender.py).
"""
import argparse, codecs, functools, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import wire  # noqa: E402
import sender  # noqa: E402
import pw_users  # noqa: E402

RETRY_S = 5          # s before pw-dump starts again after it ended (PipeWire restarted, not yet up)
DUMP_TIMEOUT = 5     # s, --print's one dump
READ_SIZE = 65536


# The sensors' shared sender (sender.py): a state the bus missed while away goes again once it is back (#3801)
Sender = functools.partial(sender.Sender, src="pipewire")


class Batches:
    """pw-dump --monitor's output, one JSON array after another, cut into whole arrays as the bytes come."""

    def __init__(self):
        self.buf = ""
        # A character cut between two reads (an ä in an app's name) waits for its other half, not two U+FFFD (#4690)
        self.text = codecs.getincrementaldecoder("utf-8")("replace")

    def feed_bytes(self, chunk):
        return self.feed(self.text.decode(chunk))

    def feed(self, text):
        self.buf += text
        out = []
        # pw-dump indents what is inside, so a "]" at a line's start ends a whole array (a string can't hold a raw
        # newline). Until one has come there is nothing to decode: the first dump is ~1 MB, read in 64 kB pieces.
        while (cut := self.buf.find("\n]")) >= 0:
            piece, self.buf = self.buf[:cut + 2], self.buf[cut + 2:]
            try:
                out.append(json.loads(piece))
            except ValueError:
                print("pipewire: a batch from pw-dump didn't parse; skipped", flush=True)
        return out


def follow(in_use):
    """One pw-dump --monitor until it ends; every batch updates the graph and sends what changed."""
    graph = pw_users.Graph()
    proc = subprocess.Popen(["pw-dump", "--monitor", "--no-colors"], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    batches = Batches()
    try:
        while True:
            chunk = os.read(proc.stdout.fileno(), READ_SIZE)
            if not chunk:
                break
            got = batches.feed_bytes(chunk)
            for batch in got:
                graph.apply(batch)
            if got:
                in_use.update(graph)
    finally:
        proc.kill()
        proc.wait()
    in_use.update(pw_users.Graph())     # PipeWire went: nobody records any more


def on_bus(send, topic):
    """The apps the bus holds as on for mic.in_use or camera.in_use (pw_users.InUse), None when it didn't answer. The
    app's name from data: the key is cut at wire.MAX_KEY, and a long name would go off and on again."""
    got = send.states(topic)
    return None if got is None else {m["data"].get("app") or m.get("key") for m in got if m["data"].get("on") is True}


def run(directory):
    send = Sender(directory)
    in_use = pw_users.InUse(send, on_bus=lambda topic: on_bus(send, topic))
    while True:
        try:
            follow(in_use)
            print("pipewire: pw-dump ended", flush=True)
        except OSError as e:
            print(f"pipewire: {e}", flush=True)
        time.sleep(RETRY_S)


def snapshot():
    graph = pw_users.Graph()
    out = subprocess.run(["pw-dump", "--no-colors"], capture_output=True, text=True, timeout=DUMP_TIMEOUT).stdout
    graph.apply(json.loads(out or "[]"))
    return {k: sorted(v) for k, v in pw_users.users(graph).items()}


def main():
    ap = argparse.ArgumentParser(description="The microphone and the camera in use on the signal bus")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--print", action="store_true")
    args = ap.parse_args()
    if args.print:
        print(json.dumps(snapshot()))
        return
    try:
        run(args.dir or wire.runtime_dir())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
