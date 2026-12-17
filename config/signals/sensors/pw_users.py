"""Who uses the microphone and the camera, from PipeWire's objects (Dashboard #3768): mic.in_use and camera.in_use
(state) {app, on}, keyed by app. pipewire.py feeds it `pw-dump --monitor`'s batches; this file only reads them.

The microphone is in use by an app when one of its capture streams (Stream/Input/Audio) runs. Not counted:
  - a stream that records what plays (a sink's monitor: OBS's desktop audio, a visualiser), told by its props or by
    its links coming from a sink or another app's output;
  - a peak meter (stream.monitor: pavucontrol's level bars);
  - the sound system's own plumbing: a filter chain's half (node.passive, node.link-group: the MacBook's mic DSP),
    and the clients in OWN: PipeWire, WirePlumber, EasyEffects (a filter between the mic and the app, which runs
    whenever its input effects are on), and Quickshell, whose PwNodePeakMonitor is Nightdrive's own level meter
    (the bar's microphone icon, Dictation's and Recorder's meters), and the Sound menu's mic meter (OWN_NODES).
The camera is in use when a camera node (Video/Source from v4l2 or libcamera, not a screen share's Video/Source)
runs; the app is the one whose stream is linked to it. An app that opens /dev/video* itself, not through PipeWire,
isn't seen (Firefox and Chromium go through PipeWire only when their PipeWire camera setting is on).
"""

OWN = {"pipewire", "wireplumber", "easyeffects", "quickshell", "qs"}
# Nightdrive's own recorders by node.name: the Sound menu's mic meter is a pw-record (quickshell/VolumeMenu.qml).
# The same rules as the top bar's microphone icon (topbar/scripts/privacy), so the two agree.
OWN_NODES = {"nightdrive-mic-meter"}
CAMERA_APIS = {"v4l2", "libcamera"}
UNKNOWN = "unknown"      # a running camera no stream is linked to yet (a link comes a moment later)


def slim(obj):
    """What this file reads of one pw-dump object, so the process keeps a few kB instead of every param."""
    info = obj.get("info") or {}
    kind = obj.get("type", "").rsplit(":", 1)[-1]
    if kind == "Link":
        return {"kind": kind, "out": info.get("output-node-id"), "in": info.get("input-node-id")}
    return {"kind": kind, "state": info.get("state"), "props": info.get("props") or {}}


class Graph:
    """PipeWire's nodes, links and clients by id, kept up to date from pw-dump's batches."""
    KEEP = {"Node", "Link", "Client"}

    def __init__(self):
        self.objects = {}

    def apply(self, batch):
        """One batch: an object with info is new or changed (pw-dump sends it whole), one without is removed."""
        for obj in batch if isinstance(batch, list) else []:
            if not isinstance(obj, dict) or "id" not in obj:
                continue
            if obj.get("info") is None:
                self.objects.pop(obj["id"], None)
            elif obj.get("type", "").rsplit(":", 1)[-1] in self.KEEP:
                self.objects[obj["id"]] = slim(obj)

    def nodes(self):
        return {i: o for i, o in self.objects.items() if o["kind"] == "Node"}

    def links(self):
        return [o for o in self.objects.values() if o["kind"] == "Link"]


def truthy(v):
    return v is True or str(v).lower() == "true"


def client_props(graph, props):
    c = graph.objects.get(props.get("client.id"))
    return c["props"] if c and c["kind"] == "Client" else {}


def binary(graph, props):
    return (props.get("application.process.binary") or client_props(graph, props).get("application.process.binary")
            or "").lower()


def app_name(graph, props):
    cp = client_props(graph, props)
    return (props.get("application.name") or cp.get("application.name") or props.get("application.process.binary")
            or cp.get("application.process.binary") or props.get("node.name") or UNKNOWN)


def records_mic(graph, node_id, node, nodes, links):
    p = node["props"]
    if p.get("media.class") != "Stream/Input/Audio" or node["state"] != "running":
        return False
    if p.get("node.name") in OWN_NODES or p.get("media.name") == "Peak detect":
        return False
    if truthy(p.get("stream.monitor")) or truthy(p.get("stream.capture.sink")) or truthy(p.get("node.passive")):
        return False
    if p.get("node.link-group") or str(p.get("target.object", "")).endswith(".monitor"):
        return False
    if binary(graph, p) in OWN:
        return False
    # Where its sound comes from: a sink (a monitor) or another app's output isn't the microphone. No links yet
    # (they come a moment after the state) counts: a capture stream records a source unless it says otherwise.
    froms = [nodes.get(lk["out"], {}).get("props", {}).get("media.class", "") for lk in links if lk["in"] == node_id]
    froms = [c for c in froms if c]
    return not froms or any(c.startswith("Audio/Source") for c in froms)


def is_camera(node):
    p = node["props"]
    return (p.get("media.class") == "Video/Source" and node["state"] == "running"
            and (p.get("device.api") in CAMERA_APIS or p.get("media.role") == "Camera"))


def users(graph):
    """{"mic": {app, …}, "camera": {app, …}}: who uses each now."""
    nodes, links = graph.nodes(), graph.links()
    mic = {app_name(graph, n["props"]) for i, n in nodes.items() if records_mic(graph, i, n, nodes, links)}
    camera = set()
    for i, n in nodes.items():
        if not is_camera(n):
            continue
        streams = [nodes[lk["in"]]["props"] for lk in links if lk["out"] == i and lk["in"] in nodes]
        camera |= {app_name(graph, p) for p in streams if binary(graph, p) not in OWN} if streams else {UNKNOWN}
    return {"mic": mic, "camera": camera}


class InUse:
    """Sends mic.in_use / camera.in_use on a change: on true when an app starts, false when it stops."""
    TOPICS = {"mic": "mic.in_use", "camera": "camera.in_use"}

    def __init__(self, send, on_bus=None):
        """on_bus(topic): the apps the bus holds as on for it (None: it didn't answer), read once at the first update,
        so an app that stopped while this sensor was down goes as off instead of staying on (#4690)."""
        self.send = send
        self.on_bus = on_bus
        self.last = {"mic": set(), "camera": set()}

    def update(self, graph):
        if self.on_bus is not None:
            for what, topic in self.TOPICS.items():
                self.last[what] |= set(self.on_bus(topic) or ())
            self.on_bus = None
        now = users(graph)
        for what, topic in self.TOPICS.items():
            for app in sorted(now[what] - self.last[what]):
                self.send(topic, {"app": app, "on": True}, "state")
            for app in sorted(self.last[what] - now[what]):
                self.send(topic, {"app": app, "on": False}, "state")
        self.last = now
