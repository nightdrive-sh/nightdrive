"""Every slicer setting Forge lets be changed (#5491): one list of keys, the print's and the material's, for the
window, `nightforge set` and `nightforge material`, and what Claude proposes (model_offer.py). The choices of #5403
(material, copies, infill, supports, way up) stay choices.py's; `set` takes them too (tuning_cli.py).

Three layers, each over the one before:
- the bundled profiles (profiles/*.ini), never changed;
- a material's own values, the user's: `materials` in the shared settings' forge.json ({"pla": {"nozzle": 195}}), so
  every machine that prints to the printer slices the same (docs/sync.md). The material editor and Claude's "PLA's
  default" both write there;
- a print's own, in its project.json: `tuned` for the print's keys, and `tuned_material` for a material's, by material
  ({"pla": {"nozzle": 195}}): changed to PETG it prints at PETG's, and its 195 is there again when it goes back to PLA.

A value is checked against its key's limits wherever it is read, not only when written: a project.json may be somebody
else's (a copied folder), and the shared settings come from other machines. What reaches the slicer is a number or one
of a few words, never text of its own.

Where a print key goes: "object" ones are a model's own (its brim, walls …), carried by choices.settings into the plate
of one model and into each model's part of a plate of several; "plate" ones are the whole plate's (layer height, seam),
given to the slicer beside the profiles. A plate of several has only its plate keys and the material's."""
import functools
import os
import re
import sys

import slicer

sys.path.insert(1, os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts"))

AREA, KEY = "forge", "materials"       # ndsettings: ~/.config/nightdrive/settings/forge.json
NOZZLE_MOST, BED_MOST = 260, 100       # °C: the Ender-3 V3 SE's hot end and bed, as its firmware allows
DEFAULT_WORDS = ("default", "auto", "reset", "")


class TuningError(Exception):
    """Its text is for the user (or Claude)."""


class Key:
    """kind: int, number (two decimals), flag (on/off) or choice. where: material, object or plate (above). source:
    the profile its value comes from; scale: stored as a percentage of the slicer's value (flow)"""
    def __init__(self, name, slicer_key, label, kind, unit="", low=None, high=None, options=(), where="material",
                 source="filament", scale=1, about=""):
        self.name, self.slicer, self.label, self.kind, self.unit = name, slicer_key, label, kind, unit
        self.low, self.high, self.options, self.where, self.source, self.scale = low, high, options, where, source, scale
        self.about = about

    @property
    def material(self):
        return self.where == "material"


PATTERNS = ("grid", "gyroid", "cubic", "adaptivecubic", "honeycomb", "3dhoneycomb", "triangles", "rectilinear", "line",
            "concentric", "lightning")
PRINT_KEYS = (
    Key("layer_height", "layer_height", "Layer height", "number", "mm", 0.06, 0.32, where="plate", source="print",
        about="thinner is finer and slower"),
    Key("brim", "brim_width", "Brim", "number", "mm", 0, 20, where="object", source="print",
        about="a flat rim around its base that holds it down"),
    Key("walls", "perimeters", "Walls", "int", "", 1, 10, where="object", source="print"),
    Key("top_layers", "top_solid_layers", "Top layers", "int", "", 0, 20, where="object", source="print"),
    Key("bottom_layers", "bottom_solid_layers", "Bottom layers", "int", "", 0, 20, where="object", source="print"),
    Key("supports_from_bed", "support_material_buildplate_only", "Supports only from the bed", "flag",
        where="object", source="print", about="no supports standing on the model itself"),
    Key("infill_pattern", "fill_pattern", "Infill pattern", "choice", options=PATTERNS, where="plate", source="print"),
    Key("seam", "seam_position", "Seam", "choice", options=("aligned", "nearest", "rear", "random"), where="plate",
        source="print", about="where each layer's outline begins and ends"),
    Key("ironing", "ironing", "Ironing", "flag", where="plate", source="print",
        about="the nozzle goes over the top surfaces again to smooth them"),
)
MATERIAL_KEYS = (
    Key("nozzle", "temperature", "Nozzle", "int", "°C", 150, NOZZLE_MOST,
        about="after the first layer; the first layer follows it unless set apart"),
    Key("nozzle_first_layer", "first_layer_temperature", "Nozzle, first layer", "int", "°C", 150, NOZZLE_MOST),
    Key("bed", "bed_temperature", "Bed", "int", "°C", 0, BED_MOST,
        about="after the first layer; the first layer follows it unless set apart"),
    Key("bed_first_layer", "first_layer_bed_temperature", "Bed, first layer", "int", "°C", 0, BED_MOST),
    Key("fan", "max_fan_speed", "Fan", "int", "%", 0, 100, about="the part cooling fan at its most"),
    Key("fan_min", "min_fan_speed", "Fan at least", "int", "%", 0, 100),
    Key("fan_off_layers", "disable_fan_first_layers", "Layers without fan", "int", "", 0, 10,
        about="the first layers, printed with the fan off"),
    Key("flow", "extrusion_multiplier", "Flow", "int", "%", 80, 120, scale=100),
    Key("max_volumetric_speed", "filament_max_volumetric_speed", "Most flow", "number", "mm³/s", 1, 25,
        about="how much plastic the hot end melts a second: caps the speed"),
    Key("retraction", "filament_retract_length", "Retraction", "number", "mm", 0, 6, source="printer",
        about="pulled back before a move, against stringing"),
    Key("retraction_speed", "filament_retract_speed", "Retraction speed", "int", "mm/s", 10, 60, source="printer"),
)
KEYS = {k.name: k for k in PRINT_KEYS + MATERIAL_KEYS}
# A material key whose value in the printer's profile has another name than the filament's override of it
PRINTER_NAMES = {"filament_retract_length": "retract_length", "filament_retract_speed": "retract_speed"}
# Set alone, these carry the first layer along by as much as they move (the profile's first layer is 5 °C hotter)
FOLLOWS = {"nozzle_first_layer": "nozzle", "bed_first_layer": "bed"}


def key(name):
    k = KEYS.get(str(name).strip().lower().replace("-", "_").replace(" ", "_"))
    if not k:
        raise TuningError("no setting %s: there are %s" % (name, ", ".join(KEYS)))
    return k


def limits(k):
    if k.kind == "flag":
        return "on or off"
    if k.kind == "choice":
        return "one of " + ", ".join(k.options)
    return "%s to %s%s" % (number(k.low), number(k.high), " " + k.unit if k.unit else "")


def number(v):
    return ("%.2f" % v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def parse(k, value):
    """A value as given (195, "195 °C", "0.12mm", "on", 30.0), as the key keeps it; TuningError when it isn't one"""
    wrong = TuningError("%s is %s" % (k.label, limits(k)))
    if k.kind == "flag":
        if isinstance(value, bool):
            return value
        v = str(value).strip().lower()
        if v in ("on", "yes", "true", "1"):
            return True
        if v in ("off", "no", "false", "0"):
            return False
        raise wrong
    if k.kind == "choice":
        v = str(value).strip().lower()
        if v not in k.options:
            raise wrong
        return v
    if isinstance(value, bool):
        raise wrong
    text = re.sub(r"\s*(°\s*c|°|c|%|mm³/s|mm3/s|mm/s|mm)$", "", str(value).strip().lower())
    try:
        v = float(text)
    except ValueError:
        raise wrong from None
    if v != v or not k.low <= v <= k.high:          # NaN too
        raise wrong
    if k.kind == "int":
        if v != int(v):
            raise TuningError("%s is a whole number, %s" % (k.label, limits(k)))
        return int(v)
    return round(v, 2)


def clean(values, keys):
    """Of a dict read from a file, the known keys of `keys` with a value they take; the rest left out without a word"""
    out = {}
    if not isinstance(values, dict):
        return out
    for name, v in values.items():
        k = KEYS.get(name)
        if k and k in keys:
            try:
                out[name] = parse(k, v)
            except TuningError:
                pass
    return out


def text(k, v):
    """As the window says it: "195 °C", "0.12 mm", "on" """
    if k.kind == "flag":
        return "on" if v else "off"
    if k.kind == "choice":
        return v
    return number(v) + (" " + k.unit if k.unit else "")


@functools.lru_cache(maxsize=None)
def profile(kind, name):
    """A bundled profile's values, read once: they are the plugin's files, which change only with an update"""
    return slicer.values(slicer.profile(kind, name))


def bundled(k, material=None, quality=slicer.QUALITY, printer=slicer.PRINTER):
    """A key's value in the bundled profiles"""
    if k.material and k.source == "filament":
        import materials
        raw = profile("filament", materials.base(material)).get(k.slicer)
    elif k.source == "printer":
        raw = profile("printer", printer).get(PRINTER_NAMES.get(k.slicer, k.slicer))
    else:
        raw = profile("print", quality).get(k.slicer)
    return from_slicer(k, raw)


def from_slicer(k, raw):
    raw = str(raw if raw is not None else "").strip().rstrip("%")
    if k.kind == "flag":
        return raw == "1"
    if k.kind == "choice":
        return raw
    v = float(raw or 0) * k.scale
    return int(round(v)) if k.kind == "int" else round(v, 2)


def to_slicer(k, v):
    if k.kind == "flag":
        return "1" if v else "0"
    if k.kind == "choice":
        return v
    return number(v / k.scale if k.scale != 1 else v)


# --- A material's own values, the user's ---

def all_own():
    import ndsettings
    found = ndsettings.get(AREA, KEY)
    return found if isinstance(found, dict) else {}


def own(material):
    """The user's values of a material, as changed from its profile"""
    return clean(all_own().get(material), MATERIAL_KEYS)


def known(material):
    """Forge's own or one of the user's (materials.py); TuningError when it is neither"""
    import materials
    materials.base(material)


def material_given(material, changes):
    """{key: value or None} checked, by the keys' names"""
    known(material)
    given = {}
    for name, v in changes.items():
        k = key(name)
        if not k.material:
            raise TuningError("%s is a print's setting, not a material's: nightforge set PRINT %s VALUE" % (k.label, k.name))
        given[k.name] = None if v is None or str(v).strip().lower() in DEFAULT_WORDS else parse(k, v)
    return given


def material_preview(material, changes):
    """What set_material would change, without changing it: [(key, was, now)] of the values in effect"""
    given = material_given(material, changes)
    mine = own(material)
    for name, v in given.items():
        if v is None or redundant(name, v, material):
            mine.pop(name, None)
        else:
            mine[name] = v
    before, after = material_values(material), material_values(material, mine=mine)
    return [(k, before[k], after[k]) for k in before if before[k] != after[k]]


def redundant(name, v, material):
    """Whether a value given is the profile's, nothing of the user's own. Never a first layer's: one left out follows
    its nozzle or bed, so its profile's value typed in is kept to pin it there"""
    return name not in FOLLOWS and v == bundled(KEYS[name], material)


def set_material(material, changes):
    """{key: value or None (back to its profile's)} into the material's own values. Returns them"""
    given = material_given(material, changes)
    import ndsettings

    def change(values):
        everything = values.get(KEY) if isinstance(values.get(KEY), dict) else {}
        mine = clean(everything.get(material), MATERIAL_KEYS)
        for name, v in given.items():
            if v is None or redundant(name, v, material):
                mine.pop(name, None)            # the profile's value again: nothing of its own
            else:
                mine[name] = v
        rest = {m: x for m, x in everything.items() if m != material}
        return {KEY: {**rest, **({material: mine} if mine else {})} or None}
    ndsettings.update(AREA, change)
    return own(material)


def material_values(material, over=None, mine=None):
    """Each material key's value in effect: the profile's, the user's (mine: others than those saved), then `over` (a
    print's own). A first layer set in neither follows its key by as much as that moved; the fan's least is never
    above its most"""
    known(material)
    base = {k.name: bundled(k, material) for k in MATERIAL_KEYS}
    mine = {**(own(material) if mine is None else mine), **(over or {})}
    out = {**base, **mine}
    for first, of in FOLLOWS.items():
        if first not in mine:
            high = KEYS[first].high
            out[first] = max(KEYS[first].low, min(high, base[first] + out[of] - base[of]))
    out["fan_min"] = min(out["fan_min"], out["fan"])
    return out


# --- A print's own ---

def print_own(d):
    return clean(d.get("tuned"), PRINT_KEYS)


def print_material_own(d, material=None):
    m = material or d["material"]
    every = d.get("tuned_material")
    return clean(every.get(m) if isinstance(every, dict) else None, MATERIAL_KEYS)


def several(d):
    return bool(d.get("parts"))


def forge_value(k, d):
    """A print key's value without the print's own: the designer's or Forge's rules' (project.json's settings), else the
    profile's"""
    raw = (d.get("settings") or {}).get(k.slicer)
    return from_slicer(k, raw) if raw is not None and k.where == "object" else bundled(k)


def set_print(d, changes):
    """{key: value or None (back to the default)} into the print's own (d, saved by the caller). A material key is the
    print's own for the material it has. Returns [(key, was, now)] of those that changed, values in effect"""
    before = values(d)
    tuned, mat = print_own(d), print_material_own(d)
    for name, v in changes.items():
        k = key(name)
        if several(d) and k.where == "object":
            raise TuningError("%s is each model's own on a plate of several: set it on the model and lay the plate out "
                              "again" % k.label)
        v = None if v is None or str(v).strip().lower() in DEFAULT_WORDS else parse(k, v)
        mine = mat if k.material else tuned
        # The default's value is no value of its own: the print follows the default again when that changes
        if v is not None and k.name not in FOLLOWS and \
                v == (material_values(d["material"])[k.name] if k.material else forge_value(k, d)):
            v = None
        if v is None:
            mine.pop(k.name, None)
        else:
            mine[k.name] = v
    d["tuned"] = tuned or None
    kept = d.get("tuned_material")
    every = {m: clean(x, MATERIAL_KEYS) for m, x in (kept if isinstance(kept, dict) else {}).items()
             if isinstance(x, dict) and m != d["material"]}
    if mat:
        every[d["material"]] = mat
    d["tuned_material"] = {m: x for m, x in every.items() if x} or None
    after = values(d)
    return [(k, before[k], after[k]) for k in KEYS if before[k] != after[k]]


def values(d, material=None):
    """Every key's value in effect for the print"""
    out = {k.name: forge_value(k, d) for k in PRINT_KEYS}
    out.update(print_own(d))
    out.update(material_values(material or d["material"], print_material_own(d, material)))
    return out


def object_settings(d):
    """The print's own object keys as the slicer names them, for choices.settings (and so a plate's parts)"""
    return {KEYS[n].slicer: to_slicer(KEYS[n], v) for n, v in print_own(d).items() if KEYS[n].where == "object"}


def slicer_pairs(d):
    """What the slicer is given beside the profiles: the print's plate keys, and the material's values that differ from
    its profile (the user's and the print's own)"""
    out = {KEYS[n].slicer: to_slicer(KEYS[n], v) for n, v in print_own(d).items() if KEYS[n].where == "plate"}
    for name, v in material_values(d["material"], print_material_own(d)).items():
        k = KEYS[name]
        if v != bundled(k, d["material"]):
            out[k.slicer] = to_slicer(k, v)
    return out


def describe(k, v):
    return {"key": k.name, "label": k.label, "kind": k.kind, "unit": k.unit, "low": k.low, "high": k.high,
            "options": list(k.options), "value": v, "text": text(k, v), "about": k.about}


def print_settings(d):
    """Each key for the window and Claude: its value in effect, the default it has without the print's own (the
    material's, as the user has it), whether it is the print's own, and where it goes"""
    now = values(d)
    mine = {**print_own(d), **print_material_own(d)}
    of_material = material_values(d["material"])
    out = []
    for k in PRINT_KEYS + MATERIAL_KEYS:
        if several(d) and k.where == "object":
            continue
        default = of_material[k.name] if k.material else forge_value(k, d)
        out.append({**describe(k, now[k.name]), "scope": "material" if k.material else "print",
                    "own": k.name in mine, "default": default, "default_text": text(k, default)})
    return out


def material_info(material):
    """A material for a list: its name, the temperatures in effect, and each key with its profile's value and whether
    the user changed it"""
    v = material_values(material)
    mine = own(material)
    keys = []
    for k in MATERIAL_KEYS:
        b = bundled(k, material)
        keys.append({**describe(k, v[k.name]), "own": k.name in mine, "bundled": b, "bundled_text": text(k, b)})
    import materials
    made = materials.custom().get(material)
    return {"id": material, "name": materials.label(material), "base": made["base"] if made else None,
            "custom": bool(made), "nozzle": v["nozzle"], "bed": v["bed"], "changed": sorted(mine), "settings": keys}
