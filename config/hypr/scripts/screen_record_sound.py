"""The sound of a screen recording (screen-record, #5762): the microphone, the computer's own sound, both, or none.

The choice is in the shared settings (screen-recording.json: microphone, computer_sound; Tools › Screen Recording
changes it), none by default. wf-recorder takes one source. For both it records the computer's sound, and the
microphone is linked to the same stream, where PipeWire mixes them: no virtual device, which would show in the sound
menus and stay after a crash. The sources are the defaults, and follow when another becomes the default meanwhile
(headphones taken off): wf-recorder's own by itself, the linked microphone with every link() call.
"""
import json
import subprocess

import ndsettings

AREA = "screen-recording"
COMPUTER, MICROPHONE = "@DEFAULT_MONITOR@", "@DEFAULT_SOURCE@"
BITRATE = 192_000


def chosen():
    """(microphone, the computer's sound) as the user has them."""
    values = ndsettings.read(AREA)
    return values.get("microphone") is True, values.get("computer_sound") is True


def graph():
    """PipeWire's objects; none when it doesn't answer."""
    try:
        out = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=3).stdout
        return [o for o in json.loads(out) if isinstance(o, dict)]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def props(o):
    return (o.get("info") or {}).get("props") or {}


def default(objects, kind):
    """The id of the default node, kind "source" or "sink", or None. With no microphone the Pulse side offers an
    output's monitor as the default source, so what the node is gets checked."""
    name = next((e["value"].get("name") for o in objects for e in o.get("metadata") or []
                 if e.get("key") == f"default.audio.{kind}" and isinstance(e.get("value"), dict)), None)
    classes = "Audio/Source" if kind == "source" else ("Audio/Sink", "Audio/Duplex")
    return next((o["id"] for o in objects if name and props(o).get("node.name") == name
                 and str(props(o).get("media.class")).startswith(classes)), None)


def plan():
    """(wf-recorder's arguments, whether the microphone is to be linked too, what was chosen but isn't there)."""
    microphone, computer = chosen()
    if not (microphone or computer):
        return [], False, []
    objects = graph()
    missing = []
    if microphone and default(objects, "source") is None:
        microphone = False
        missing.append("microphone")
    if computer and default(objects, "sink") is None:
        computer = False
        missing.append("sound output")
    if not (microphone or computer):
        return [], False, missing
    source = COMPUTER if computer else MICROPHONE
    return ["-a" + source, "-C", "aac", "-P", f"b={BITRATE}"], microphone and computer, missing


def ports(objects, node, direction):
    """A node's ports, left before right."""
    found = [o for o in objects if str(o.get("type")).endswith(":Port") and props(o).get("node.id") == node
             and (o["info"].get("direction") == direction)]
    return [o["id"] for o in sorted(found, key=lambda o: props(o).get("port.id", 0))]


def recorded(objects, pid):
    """The stream that wf-recorder with this pid records, and its ports; (None, []) before it has them."""
    stream = next((o["id"] for o in objects if props(o).get("media.class") == "Stream/Input/Audio"
                   and str(props(o).get("application.process.id")) == str(pid)), None)
    into = ports(objects, stream, "input") if stream is not None else []
    return (stream, into) if into else (None, [])


def pairs(objects, node, into):
    """Links from a node to a stream's ports: a source of one channel to both, of one with many the first two."""
    out = ports(objects, node, "output")[:2] if node is not None else []
    return {(out[min(i, len(out) - 1)], port) for i, port in enumerate(into)} if out else set()


def changes(objects, pid):
    """(links to make, links to take away), as (output port, input port), for the default microphone to go to the
    recording; None before the recording has its stream."""
    stream, into = recorded(objects, pid)
    if stream is None:
        return None
    want = pairs(objects, default(objects, "source"), into)
    kinds = {o["id"]: str(props(o).get("media.class")) for o in objects}
    now = {(o["info"]["output-port-id"], o["info"]["input-port-id"]) for o in objects
           if str(o.get("type")).endswith(":Link") and o["info"].get("input-node-id") == stream
           and kinds.get(o["info"].get("output-node-id"), "").startswith("Audio/Source")}
    return sorted(want - now), sorted(now - want)


def pw_link(links, *args):
    for a, b in links:
        subprocess.run(["pw-link", *args, str(a), str(b)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def link(pid):
    """Links the default microphone to the recording; again when another has become the default. False while the
    recording has no stream yet: wf-recorder opens it a moment after the file."""
    found = changes(graph(), pid)
    if found is None:
        return False
    pw_link(found[0])
    pw_link(found[1], "-d")
    return True


def release(pid):
    """Lets a recorder that waits for sound end: with its only microphone gone (unplugged) its stream is linked to
    nothing, and wf-recorder waits for a sound that never comes before it writes the file's end. Any will do, so it
    gets the output's for that moment."""
    objects = graph()
    stream, into = recorded(objects, pid)
    if stream is not None and not any(str(o.get("type")).endswith(":Link") and o["info"].get("input-node-id") == stream
                                      for o in objects):
        pw_link(sorted(pairs(objects, default(objects, "sink"), into)))


def words(audio, link):
    """What a plan() records, in words; "" for a silent recording."""
    if not audio:
        return ""
    computer = audio[0] == "-a" + COMPUTER
    return " and ".join(["the computer's sound"] * computer + ["the microphone"] * (link or not computer))
