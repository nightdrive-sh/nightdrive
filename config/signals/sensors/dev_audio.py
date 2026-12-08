"""The sound output on the signal bus (Dashboard #3758): audio.output (state) {device, kind}, the default output as
the Sound menu shows it. devices.py follows `pactl subscribe` (PipeWire's pulse server tells each change of the
server's default and of the sinks) and asks for the default and the sinks again, a moment after a burst of changes.

kind: bluetooth (bluez_…), airplay (raop_…, or any output over the network), headphones (the active port or the
sink is the headphone jack), else speakers. Only a change of device or kind is sent: a volume change touches the
sink too, and isn't one.
"""
import json, os, subprocess

PACTL_TIMEOUT = 3     # s
NETWORK = ("raop", "roc", "tunnel", "snapcast", "rtp", "pulse-tunnel")


def kind(sink):
    name = sink.get("name", "")
    props = sink.get("properties") or {}
    if name.startswith("bluez_") or props.get("device.api") == "bluez5":
        return "bluetooth"
    if name.lower().startswith(NETWORK) or props.get("node.network") in (True, "true"):
        return "airplay"
    port = (sink.get("active_port") or "").lower()
    if "headphone" in port or "headphone" in name.lower() or props.get("device.form_factor") == "headphone":
        return "headphones"
    return "speakers"


def output(default, sinks):
    """{device, kind} of the default sink, or None when there is none (PipeWire starting, no device)."""
    sink = next((s for s in sinks if s.get("name") == default), None)
    if sink is None:
        return None
    return {"device": sink.get("description") or default, "kind": kind(sink)}


def read():
    """(default sink's name, [sinks]) from pactl, or (None, []) when PipeWire doesn't answer."""
    try:
        default = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True,
                                 timeout=PACTL_TIMEOUT).stdout.strip()
        sinks = json.loads(subprocess.run(["pactl", "-f", "json", "list", "sinks"], capture_output=True, text=True,
                                          timeout=PACTL_TIMEOUT).stdout or "[]")
        return default or None, sinks if isinstance(sinks, list) else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, []


def relevant(line):
    """A line of `pactl subscribe` that may change the output: the server (its default) or a sink."""
    return "on server" in line or "on sink #" in line


class Lines:
    """`pactl subscribe`'s output, read straight from its fd (#4682). A buffered readline() per GLib wake-up left the
    rest of a burst (pactl writes several lines at once) in Python's buffer, where GLib never woke for it: a change
    then waited for the next event. read() takes all there is without blocking and returns the whole lines."""

    def __init__(self, fd):
        self.fd = fd
        self.rest = b""
        os.set_blocking(fd, False)

    def read(self):
        """The complete lines that came, [] when none yet, or None once pactl has closed its end."""
        chunks = []
        while True:
            try:
                b = os.read(self.fd, 65536)
            except BlockingIOError:
                break
            if not b:
                if not chunks:
                    return None
                break
            chunks.append(b)
        *lines, self.rest = (self.rest + b"".join(chunks)).split(b"\n")
        return [line.decode("utf-8", "replace") for line in lines]


class Audio:
    def __init__(self, send):
        self.send = send
        self.last = None

    def update(self, default, sinks):
        out = output(default, sinks)
        if out is not None and out != self.last:
            self.last = out
            self.send("audio.output", out, "state")
