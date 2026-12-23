"""The demo's control surface (studiolive.py): a made-up song whose knobs, presets, picks and Undo work, with no Studio
and no sound. It takes what the page sends as it is: Studio's own checks are in plugins/studio/app/remote.js. The presets
and the instruments' names are read from Studio's own files (none of them in a copy of Companion without the repo)."""
import copy
import json
import math
import os
import re
import threading
import time

import sharedjs
import studiolive

TRACKS = [
    {"id": 1, "name": "Drums", "kind": "drums", "kit": "808"},
    {"id": 2, "name": "Bass", "kind": "synth",
     "synth": {"wave": 0.67, "bright": 0.3, "shape": 0.35, "length": 0.35, "width": 0.1, "motion": 0, "bite": 0.55,
               "sub": 0.5, "resonance": 0.2, "glide": 0.2, "octave": -1, "mono": True},
     "effects": [{"type": "drive", "on": True, "params": {"drive": 0.25, "tone": 0.65, "character": 0, "mix": 1}},
                 {"type": "delay", "on": False, "params": {"time": 0.3, "feedback": 0.35, "tone": 0.6, "spread": 0, "mix": 0.3}}]},
    {"id": 3, "name": "Keys", "kind": "sampled", "program": 0, "sound": {}},
    {"id": 4, "name": "Bells", "kind": "fm",
     "fm": {"tone": 0.45, "shape": 0.04, "bell": 0.9, "length": 0.8, "bite": 0.3, "width": 0.35, "motion": 0,
            "glide": 0, "octave": 0, "mono": False},
     "effects": [{"type": "reverb", "on": True, "params": {"size": 0.8, "decay": 0.65, "tone": 0.5, "mix": 0.3}}]},
]
MASTER = [{"type": "compressor", "on": True, "params": {}}, {"type": "eq", "on": False, "params": {}}]
OWN = {"synth": ("synth",), "fm": ("fm",), "sampled": ("program", "sound"), "drums": ("kit",), "audio": ()}
KITS = [{"id": i, "name": n} for i, n in (("808", "808"), ("909", "909"), ("lofi", "Lo-fi"), ("gm:0", "Acoustic"),
                                         ("gm:8", "Room"), ("gm:32", "Jazz"), ("gm:40", "Brushes"))]
TEMPO = 110


def _text(*path):
    try:
        with open(os.path.join(sharedjs.REPO, "plugins/studio", *path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def presets():
    """{"synth": {name: setting}, "fm": …, "effects": {type: {name: params}}} from presets.js, whose p(…) names its first
    seven, fm_presets.js and effects.js (whose LIST is plain JSON)"""
    text = _text("app/presets.js")
    keys = re.search(r"function p\(([^)]*), more\)", text)
    synth = {}
    for name, args, more in re.findall(r'\{ name: "([^"]+)", synth: p\(([^{)]*?)(?:, (\{[^}]*\}))?\) \}', text) if keys else ():
        own = dict(zip(keys[1].split(", "), (float(a) for a in args.split(","))))
        more = json.loads(re.sub(r"(\w+):", r'"\1":', more)) if more else {}
        synth[name] = dict(own, **{"sub": 0, "resonance": 0.2, "glide": 0, "octave": 0, "mono": False, **more})
    text = _text("app/fm_presets.js")
    base, listed = re.search(r"var DEFAULTS = (\{.*?\})", text, re.S), re.search(r"var LIST = (\[.*?\n\])", text, re.S)
    fm = {p["name"]: dict(json.loads(base[1]), **p["fm"]) for p in json.loads(listed[1])} if base and listed else {}
    listed = re.search(r"var LIST = (\[.*?\n\])", _text("app/effects.js"), re.S)
    effects = {d["type"]: {p["name"]: p["params"] for p in d["presets"]} for d in json.loads(listed[1])} if listed else {}
    return {"synth": synth, "fm": fm, "effects": effects}


def programs():
    names = re.search(r"GM_NAMES: \[&str; 128\] = \[(.*?)\];", _text("engine/src/sampled.rs"), re.S)
    return re.findall(r'"([^"]+)"', names[1]) if names else ["Grand Piano", "Bright Piano", "Electric Grand"]


class _Page(studiolive.Stream):
    def __init__(self, demo):
        super().__init__()
        self.demo, self.held, self.metered = demo, False, False

    def ask(self, body):
        return self.demo.change(self, body)

    def close(self):
        super().close()
        self.held = False


class Demo(studiolive.Live):
    def __init__(self):
        super().__init__("")
        self.lock = threading.RLock()
        self.song = {"tracks": [dict({"volume": 0.8, "pan": 0, "mute": False, "solo": False, "effects": []}, **t)
                                for t in copy.deepcopy(TRACKS)], "master": copy.deepcopy(MASTER)}
        self.undo, self.redo, self.dragged = [], [], False
        self.picked, self.era = 2, 1
        self.transport = {"playing": False, "recording": False, "counting": False, "countLeft": 0, "canRecord": True, "noTake": "",
                          "armed": None, "metronome": False, "beat": 0}
        self.keyboard = True        # a MIDI keyboard to record from
        self.presets, self.programs = presets(), programs()
        self.ticking = None

    def installed(self):
        return True

    def open_studio(self):
        return 200, {"ok": True}

    def _stream(self):
        page = _Page(self)
        page.told(self.era, self.parts())
        return page

    def parts(self):
        with self.lock:
            t = next(t for t in self.song["tracks"] if t["id"] == self.picked)
            tr = self.transport
            # As Studio.qml's noTake
            tr["noTake"] = "" if tr["armed"] else f"{t['name']} isn't armed: arm it to record onto it" if t["kind"] == "audio" \
                else "" if self.keyboard else \
                "Nothing to record from: no MIDI keyboard on the computer, and no audio track armed"
            tr["canRecord"] = not tr["noTake"]
            return copy.deepcopy({
                "song": {"name": "Night drive", "tempo": TEMPO, "bars": 32, "beatsPerBar": 4, "undo": bool(self.undo),
                         "redo": bool(self.redo)},
                "tracks": [{k: t[k] for k in ("id", "name", "kind", "volume", "pan", "mute", "solo")}
                           for t in self.song["tracks"]],
                "picked": self.picked,
                "sound": dict({"track": t["id"], "kind": t["kind"]}, **{k: t[k] for k in OWN[t["kind"]]}),
                "effects": t["effects"], "master": self.song["master"], "transport": self.transport,
                "instruments": {"kits": KITS, "programs": self.programs}})

    def change(self, page, body):
        with self.lock:
            ops = body.get("ops") or []
            page.held = body.get("held") is True
            if isinstance(body.get("levels"), bool):
                page.metered = body["levels"]
            if body.get("era") != self.era and any(o.get("op") != "button" or o.get("name") in ("undo", "redo") for o in ops):
                return {"error": "The song changed meanwhile", "stale": True}
            before = copy.deepcopy(self.song)
            try:
                for op in ops:
                    self._op(op)
            except (KeyError, IndexError, StopIteration, TypeError, AttributeError, ValueError):
                self.song = before
                return {"error": "The demo doesn't do that"}
            if self.song != before and not any(o.get("op") == "button" for o in ops):
                if not self.dragged:
                    self.undo.append(before)
                    self.redo = []
                self.dragged = True
            self.dragged = self.dragged and any(getattr(p, "held", False) for p in list(self.streams.values()))
        self._tell()
        return {}

    def _tell(self):
        parts = self.parts()
        for p in list(self.streams.values()):
            p.told(self.era, {k: v for k, v in parts.items() if p.parts.get(k) != v})

    def _tick(self, stop):
        """The beats while it plays, round the song, and the count-in's before a take"""
        while not stop.wait(60 / TEMPO):
            with self.lock:
                if stop.is_set():
                    return
                tr = self.transport
                tr["beat"] = (tr["beat"] + 1) % 128 if tr["beat"] >= 0 else tr["beat"] + 1
                if tr["counting"]:
                    tr["countLeft"] -= 1
                    tr["counting"] = tr["countLeft"] > 0
                    tr["recording"] = not tr["counting"]
            self._tell()

    def _meter(self, stop):
        """Made-up peaks ten times a second while it plays, each track with a rhythm of its own; silence at the end"""
        start = time.monotonic()
        while not stop.wait(0.1):
            beat = (time.monotonic() - start) * TEMPO / 60
            with self.lock:
                tracks = self.song["tracks"]
                solo = any(t["solo"] for t in tracks)
                levels = {str(t["id"]): 0 if t["mute"] or solo and not t["solo"] else
                          round(0.7 * t["volume"] * math.exp(-3 * (beat * (1, 2, 0.5, 1)[i % 4] % 1)), 4)
                          for i, t in enumerate(tracks)}
                sung = 0.4 + 0.2 * math.sin(beat) if self.transport["armed"] else 0
            self._loud(levels, min(1, 1.3 * max(levels.values())), sung)
        self._loud({}, 0)

    def _loud(self, levels, peak, sung=0):
        for p in list(self.streams.values()):
            if getattr(p, "metered", False):
                p.loud({"levels": levels, "peak": peak, "input": sung})

    def _op(self, op):
        what = op["op"]
        if what == "button":
            return self._button(op["name"])
        chain = self.song["master"]
        if op["track"] != "master":
            t = next(t for t in self.song["tracks"] if t["id"] == op["track"])
            chain = t["effects"]
        if what == "effect":
            fx = chain[op["index"]]
            if fx["type"] != op["type"]:
                raise ValueError("That effect is gone")
            if "preset" in op:
                fx["params"] = dict(self.presets["effects"][fx["type"]][op["preset"]])
            fx["params"].update(op.get("values") or {})
            fx["on"] = op.get("on", fx["on"])
        elif what == "pick":
            self.picked = t["id"]
        elif what == "arm":
            if t["kind"] != "audio":
                raise ValueError("Only an audio track is armed")
            self.transport["armed"] = t["id"] if op["on"] else None
        elif what == "mix":
            t.update({k: op["values"][k] for k in ("volume", "pan", "mute", "solo") if k in op["values"]})
        elif what in ("synth", "fm", "sound"):
            for k, v in op["values"].items():
                if v is None:
                    t[what].pop(k, None)
                else:
                    t[what][k] = v
        elif what == "preset":
            t[t["kind"]] = dict(self.presets[t["kind"]][op["name"]])
        elif what in ("kit", "program"):
            t[what] = op[what]
        else:
            raise ValueError(what)

    def _button(self, name):
        tr = self.transport
        if name in ("undo", "redo"):
            have, other = (self.undo, self.redo) if name == "undo" else (self.redo, self.undo)
            if have:
                other.append(self.song)
                self.song = have.pop()
                self.era += 1
                self.dragged = False
        elif name == "click":
            tr["metronome"] = not tr["metronome"]
        elif name == "punch" and tr["playing"] and not tr["counting"]:
            tr["recording"] = not tr["recording"]
        elif name in ("record", "punch"):
            # From where it stands after a bar's count-in, its beats run up to there; a press during it ends it
            counts = not tr["counting"]
            tr["beat"] += -4 if counts else tr["countLeft"]
            tr.update(playing=counts, counting=counts, countLeft=4 if counts else 0, recording=False)
        elif name in ("play", "stop", "restart"):
            tr["beat"] += tr["countLeft"]
            tr.update(counting=False, countLeft=0)
            tr["playing"] = name == "restart" or name == "play" and not tr["playing"]
            tr["recording"] = tr["recording"] and tr["playing"]
            if name == "restart":
                tr["beat"] = 0
        else:
            raise ValueError(name)
        if tr["playing"] and not self.ticking:
            self.ticking = threading.Event()
            for run in (self._tick, self._meter):
                threading.Thread(target=run, args=(self.ticking,), daemon=True).start()
        elif not tr["playing"] and self.ticking:
            self.ticking.set()
            self.ticking = None
