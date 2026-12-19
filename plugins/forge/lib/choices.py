"""What is chosen for a print besides its material and copies (#5403): its infill, its supports and which side of it lies
on the bed. Each is left to Forge until it is chosen (None): the infill is the designer's or the profile's, supports are
what the rules found (rules.settings), and the way up is Forge's own (prepare.make_printable: turned where that
leaves clearly less hanging in the air, else as the file has it). Kept in project.json as
infill, supports and down, chosen on the model's page or by accepting what Claude proposed (model_offer.py).

A plate of several models has none of them: each model on it keeps what was chosen for it alone (together.py).
numpy (orient) only where a model is turned: cli.py imports this before it knows
numpy is there (cli.engine)."""

# Which side of the model as its file has it goes on the bed: bottom is the file's own way up. Chosen, Forge turns it no
# other way (orient.best), as it doesn't a designer's 3MF
SIDES = {"bottom": (0, 0, -1), "top": (0, 0, 1), "front": (0, -1, 0), "back": (0, 1, 0), "left": (-1, 0, 0), "right": (1, 0, 0)}
# The page's words for each, and the line it shows under "Made ready to print"
SAID = {"bottom": "Laid as its file has it, as you chose", "top": "Upside down, as you chose",
        "front": "Laid on its front, as you chose", "back": "Laid on its back, as you chose",
        "left": "Laid on its left side, as you chose", "right": "Laid on its right side, as you chose"}
SUPPORTS = ("auto", "on", "off")
INFILL_MOST = 100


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
            "infill_now": int(float(fill.rstrip("%"))) if fill else profile_infill(),
            "supports_now": s.get("support_material") == "1"}


def key(d):
    """What of them the G-code depends on (prepare.slice_key)"""
    return [d.get("infill"), d.get("supports"), d.get("down")]
