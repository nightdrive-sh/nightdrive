"""The demo's control surface (studiolive.py): a made-up song whose knobs, picks and Undo work, with no Studio and no
sound. It takes what the page sends as it is: Studio's own checks are in plugins/studio/app/remote.js."""
import copy
import threading

import studiolive

TRACKS = [
    {"id": 1, "name": "Drums", "kind": "drums", "kit": "808"},
    {"id": 2, "name": "Bass", "kind": "synth",
     "synth": {"wave": 0.67, "bright": 0.3, "shape": 0.35, "length": 0.35, "width": 0.1, "motion": 0, "bite": 0.55,
               "sub": 0.5, "resonance": 0.2, "glide": 0.2, "octave": -1, "mono": True},
     "effects": [{"type": "drive", "on": True, "params": {"drive": 0.25, "tone": 0.65, "character": 0, "mix": 1}}]},
    {"id": 3, "name": "Keys", "kind": "sampled", "program": 0, "sound": {}},
    {"id": 4, "name": "Bells", "kind": "fm",
     "fm": {"tone": 0.45, "shape": 0.04, "bell": 0.9, "length": 0.8, "bite": 0.3, "width": 0.35, "motion": 0,
            "glide": 0, "octave": 0, "mono": False},
     "effects": [{"type": "reverb", "on": True, "params": {"size": 0.8, "decay": 0.65, "tone": 0.5, "mix": 0.3}}]},
]
OWN = {"synth": ("synth",), "fm": ("fm",), "sampled": ("program", "sound"), "drums": ("kit",)}
KITS = [{"id": "808", "name": "808"}, {"id": "909", "name": "909"}]


class _Page(studiolive.Stream):
    def __init__(self, demo):
        super().__init__()
        self.demo, self.held = demo, False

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
                                for t in copy.deepcopy(TRACKS)], "master": []}
        self.undo, self.redo, self.dragged = [], [], False
        self.picked, self.era = 2, 1
        self.transport = {"playing": False, "recording": False, "counting": False, "countLeft": 0, "metronome": False}

    def _stream(self):
        page = _Page(self)
        page.told(self.era, self.parts())
        return page

    def parts(self):
        with self.lock:
            t = next(t for t in self.song["tracks"] if t["id"] == self.picked)
            return copy.deepcopy({
                "song": {"name": "Night drive", "tempo": 110, "bars": 32, "beatsPerBar": 4, "undo": bool(self.undo),
                         "redo": bool(self.redo)},
                "tracks": [{k: t[k] for k in ("id", "name", "kind", "volume", "pan", "mute", "solo")}
                           for t in self.song["tracks"]],
                "picked": self.picked,
                "sound": dict({"track": t["id"], "kind": t["kind"]}, **{k: t[k] for k in OWN[t["kind"]]}),
                "effects": t["effects"], "master": self.song["master"], "transport": self.transport,
                "instruments": {"kits": KITS, "programs": ["Grand piano", "Bright piano", "Electric grand"]}})

    def change(self, page, body):
        with self.lock:
            ops = body.get("ops") or []
            page.held = body.get("held") is True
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
            parts = self.parts()
        for p in list(self.streams.values()):
            p.told(self.era, {k: v for k, v in parts.items() if p.parts.get(k) != v})
        return {}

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
            fx["params"].update(op.get("values") or {})
            fx["on"] = op.get("on", fx["on"])
        elif what == "pick":
            self.picked = t["id"]
        elif what == "mix":
            t.update({k: op["values"][k] for k in ("volume", "pan", "mute", "solo") if k in op["values"]})
        elif what in ("synth", "fm", "sound"):
            for k, v in op["values"].items():
                if v is None:
                    t[what].pop(k, None)
                else:
                    t[what][k] = v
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
        elif name in ("record", "punch"):
            tr["recording"] = not tr["recording"]
            tr["playing"] = True
        elif name in ("play", "stop", "restart"):
            tr["playing"] = name == "restart" or name == "play" and not tr["playing"]
            tr["recording"] = tr["recording"] and tr["playing"]
        else:
            raise ValueError(name)
