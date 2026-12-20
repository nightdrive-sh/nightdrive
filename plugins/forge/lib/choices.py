"""What is chosen for a print besides its material and copies (#5403): its infill, its supports and which side of it lies
on the bed, its size (#5493) and whether it is mirrored (#5494). Each is left to Forge until it is chosen (None): the infill is the designer's or the profile's, supports are
what the rules found (rules.settings), and the way up is Forge's own (prepare.make_printable: turned where that
leaves clearly less hanging in the air, else as the file has it; the file's own size, unless too big for the bed; not
mirrored). Kept in project.json as infill, supports, down, scale and mirror, chosen on the model's page or by accepting what Claude proposed (model_offer.py).

A plate of several models has none of them: each model on it keeps what was chosen for it alone (together.py).
numpy (orient) only where a model is turned: cli.py imports this before it knows
numpy is there (cli.engine)."""
import re

# Which side of the model as its file has it goes on the bed: bottom is the file's own way up. Chosen, Forge turns it no
# other way (orient.best), as it doesn't a designer's 3MF
SIDES = {"bottom": (0, 0, -1), "top": (0, 0, 1), "front": (0, -1, 0), "back": (0, 1, 0), "left": (-1, 0, 0), "right": (1, 0, 0)}
# The page's words for each, and the line it shows under "Made ready to print"
SAID = {"bottom": "Laid as its file has it, as you chose", "top": "Upside down, as you chose",
        "front": "Laid on its front, as you chose", "back": "Laid on its back, as you chose",
        "left": "Laid on its left side, as you chose", "right": "Laid on its right side, as you chose"}
SUPPORTS = ("auto", "on", "off")
# A size as a percentage of the file's own, with the source kept as it is: a figure at 5 % is a speck, and at 1000 % a
# model of a few centimetres fills the bed
SCALE_LEAST, SCALE_MOST = 5, 1000
# A measure on one axis, of the model as Forge laid it on the bed (its size: x, y, z)
AXES = {"width": 0, "depth": 1, "height": 2}
INFILL_MOST = 100
# Mirrored across one of the file's axes, its way up kept: x left to right (a left-hand bracket from a right-hand one), y
# front to back. Either gives the same shape turned half a round on the bed, but the file's left and front are what the
# user sees on the page. Top to bottom is x turned upside down, so it isn't one: the way up is Way up's
MIRRORS = {"x": "Left to right", "y": "Front to back"}
NO_MIRROR = (None, "", "auto", "default", "no", "none", "off")


class ChoiceError(Exception):
    """Its text is for the user."""


def infill(value):
    """A percentage as given (20, "20", "20%"), or None for Forge's own ("auto", "", None)"""
    if value in (None, "", "auto"):
        return None
    try:
        n = int(str(value).strip().rstrip("%"))
    except ValueError:
        raise ChoiceError("infill is a percentage from 0 to %d, or auto" % INFILL_MOST) from None
    if not 0 <= n <= INFILL_MOST:
        raise ChoiceError("infill is a percentage from 0 to %d, or auto" % INFILL_MOST)
    return n


def supports(value):
    """on, off, or None for the rules' own (auto)"""
    if value in (None, "", "auto"):
        return None
    if value not in SUPPORTS:
        raise ChoiceError("supports are auto, on or off")
    return value


def down(value):
    """A side's name, None for Forge's own way up (auto)"""
    if value in (None, "", "auto"):
        return None
    if value not in SIDES:
        raise ChoiceError("the side down is one of %s" % ", ".join(SIDES))
    return value


def scale(value):
    """A percentage of the file's own size (120, "120", "120%", 1.5 is 1.5 %), to a tenth; None for the file's own
    (100, "auto", "default", "")"""
    if value in (None, "", "auto", "default"):
        return None
    try:
        n = round(float(str(value).strip().rstrip("%").strip()), 1)
    except ValueError:
        raise ChoiceError("scale is a percentage of the file's own size, %d to %d, or auto" % (SCALE_LEAST, SCALE_MOST)) from None
    if not SCALE_LEAST <= n <= SCALE_MOST:
        raise ChoiceError("scale is a percentage of the file's own size, %d to %d, or auto" % (SCALE_LEAST, SCALE_MOST))
    return None if n == 100 else n


def mirror(value):
    """x or y (MIRRORS), or None for the file's own way (no, off, auto)"""
    v = value.strip().lower() if isinstance(value, str) else value
    if v in NO_MIRROR or v is False:
        return None
    if v not in MIRRORS:
        raise ChoiceError("mirror is x (left to right), y (front to back) or off")
    return v


def mirrored(model, axis):
    """The model mirrored across that axis (MIRRORS): the same faces turned inside out again, so they still face out"""
    import mesh
    v = model.v.copy()
    v[:, "xy".index(axis)] *= -1
    return mesh.Mesh(v, model.f[:, ::-1])


def scale_to(d, axis, mm):
    """The scale that makes it mm on one axis (width, depth, height) as it stands on the bed the way up it has, before
    Forge turns it on the bed or lays it otherwise to fit (drawn_size: a turn that comes and goes with its size)"""
    if axis not in AXES:
        raise ChoiceError("the measure is its %s" % ", ".join(AXES))
    try:
        mm = float(str(mm).strip().lower().removesuffix("mm").strip())
    except ValueError:
        raise ChoiceError("the %s is in millimetres: 50 or 50mm" % axis) from None
    now = float(standing(d)[AXES[axis]])
    if mm <= 0 or now <= 0:
        raise ChoiceError("the %s is more than 0 mm" % axis)
    return scale(scale_of(d) * mm / now) or 100.0


def scale_of(d):
    """The percentage of its file's size standing() is of: the one chosen. A print made before #5493 has no drawn_size,
    and its size is of what Forge made smaller too"""
    return float(d.get("scale") or 100) if d.get("drawn_size") else scale_now(d)


def standing(d):
    """Its size the way up it has, at its scale, before Forge fitted it to the bed"""
    return d.get("drawn_size") or d["size"]


def scale_now(d):
    """The percentage of its file's size it is printed at: the one chosen, times Forge's own if it was too big. One
    made before #5493 has the latter only in its line (rules.fit's)"""
    if d.get("scale_now"):
        return float(d["scale_now"])
    shrunk = next((m for m in (re.search(r"made smaller, to ([\d.]+) %", c) for c in d.get("changes") or []) if m), None)
    return float(d.get("scale") or 100) * (float(shrunk.group(1)) / 100 if shrunk else 1)


def scaled(d, percent):
    """Its size standing on the bed at another scale, before Forge fits it: near enough, as it may still turn it on the
    bed, lay it otherwise or make it smaller"""
    f = (percent or 100) / scale_of(d)
    return [round(float(x) * f, 1) for x in standing(d)]


def turn(model, side):
    """The model with that side on the bed"""
    import orient
    return model.turned(orient.turn([float(x) for x in SIDES[side]]))


def profile_infill():
    import slicer
    v = slicer.values(slicer.profile("print", slicer.QUALITY)).get("fill_density", "15%")
    return int(float(v.rstrip("%")))


def settings(d):
    """The slicer's settings for it: its own (the designer's and the rules'), with what was chosen over them, and the
    model's own of #5491's keys (its brim, walls …: tuning.py) over those"""
    import tuning
    out = {**(d.get("settings") or {}), **tuning.object_settings(d)}
    if d.get("infill") is not None:
        out["fill_density"] = "%d%%" % d["infill"]
    if d.get("supports") is not None:
        out["support_material"] = "1" if d["supports"] == "on" else "0"
    return out


def now(d):
    """What it is printed with now, for the window and Claude: the infill and supports in effect, and whether each was
    chosen or is Forge's"""
    s = settings(d)
    fill = s.get("fill_density")
    return {"infill": d.get("infill"), "supports": d.get("supports") or "auto", "down": d.get("down") or "auto",
            "scale": d.get("scale"), "scale_now": scale_now(d), "mirror": d.get("mirror"),
            "infill_now": int(float(fill.rstrip("%"))) if fill else profile_infill(),
            "supports_now": s.get("support_material") == "1"}


def key(d):
    """What of them the G-code depends on (prepare.slice_key)"""
    # A scale only when there is one: a print without stays sliced as it was before #5493; a mirror the same (#5494)
    return ([d.get("infill"), d.get("supports"), d.get("down")] + ([d["scale"]] if d.get("scale") else [])
            + (["mirror", d["mirror"]] if d.get("mirror") else []))
