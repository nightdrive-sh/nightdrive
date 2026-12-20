"""PrusaSlicer's command line (#4468): a plate to G-code with Forge's profiles, its time and grams, and STEP to STL."""
import os
import re
import shutil
import subprocess
import tempfile

PROFILES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "profiles")
PRINTER = "ender3-v3-se"
QUALITY = "0.20mm"
TIMEOUT = 900               # seconds; a full bed of detail takes a minute or two


class SliceError(Exception):
    """Slicing failed; its text is for the user."""


def command():
    """prusa-slicer's path, or None. FORGE_PRUSA_SLICER: one that isn't installed."""
    return os.environ.get("FORGE_PRUSA_SLICER") or shutil.which("prusa-slicer")


def profile(kind, name):
    return os.path.join(PROFILES, "%s-%s.ini" % (kind, name))


def materials():
    """The filament profiles' names: "petg", "pla"."""
    return sorted(f[9:-4] for f in os.listdir(PROFILES) if f.startswith("filament-") and f.endswith(".ini"))


def values(path):
    with open(path, encoding="utf-8") as f:
        pairs = (line.split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        return {k.strip(): v.strip() for k, v in pairs}


def material(name):
    """One of them for a list: its name, and its temperatures after the first layer."""
    v = values(profile("filament", name))
    return {"id": name, "name": v["filament_type"], "nozzle": int(v["temperature"]), "bed": int(v["bed_temperature"])}


def printer_name(printer=PRINTER):
    """As its maker writes it: the profile's name without Forge's and the nozzle's, "Ender-3 V3 SE"."""
    return re.sub(r"^Forge | [\d.]+$", "", values(profile("printer", printer))["printer_settings_id"])


def bed(printer=PRINTER):
    """(x, y, z) mm of the printer, from its profile. Its corner is at 0, 0."""
    v = values(profile("printer", printer))
    corners = [[float(n) for n in p.split("x")] for p in v["bed_shape"].split(",")]
    return (max(c[0] for c in corners), max(c[1] for c in corners), float(v["max_print_height"]))


def run(args):
    exe = command()
    if not exe:
        raise SliceError("PrusaSlicer isn't installed: sudo dnf install prusa-slicer")
    # An empty datadir: the user's own PrusaSlicer presets, if any, must not change what Forge slices
    with tempfile.TemporaryDirectory(prefix="forge-ps-") as data:
        try:
            r = subprocess.run([exe, "--datadir", data] + args, capture_output=True, text=True, errors="replace",
                               stdin=subprocess.DEVNULL, timeout=TIMEOUT, cwd=data)
        except subprocess.TimeoutExpired:
            raise SliceError("slicing took over %d minutes and was stopped" % (TIMEOUT // 60)) from None
        except OSError as e:
            raise SliceError("PrusaSlicer didn't start: %s" % e.strerror) from None
    return r.returncode, r.stdout + "\n" + r.stderr


def said(output):
    """What the slicer said besides its progress lines."""
    lines = [line.strip() for line in output.splitlines()]
    return [line for line in lines if line and not re.match(r"\d+ => |Slicing result exported|File exported", line)]


def to_stl(step, out):
    """A STEP file as triangles: PrusaSlicer reads it with its own CAD library."""
    code, output = run(["--export-stl", "-o", out, os.path.abspath(step)])
    if code != 0 or not os.path.exists(out) or not os.path.getsize(out):
        raise SliceError("the STEP file can't be read: " + (" ".join(said(output))[-300:] or "PrusaSlicer gave no reason"))


def seconds(text):
    """"1d 2h 3m 4s" """
    return sum(int(n) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u] for n, u in re.findall(r"(\d+)([dhms])", text))


def estimate(gcode):
    """The seconds, grams and layers PrusaSlicer writes in the G-code. Its time leaves out heating and homing."""
    found = {"seconds": None, "grams": None, "layers": 0}
    with open(gcode, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(";LAYER_CHANGE"):
                found["layers"] += 1
            elif line.startswith("; estimated printing time (normal mode) = "):
                found["seconds"] = seconds(line.split("= ", 1)[1])
            elif line.startswith("; total filament used [g] = "):
                found["grams"] = float(line.split("= ", 1)[1])
    return found


def slice_plate(plate, out, material, settings, printer=PRINTER, quality=QUALITY, extra=None):
    """plate.3mf to G-code at `out` (there only once it is whole). Returns the estimate, with the slicer's warnings.
    Of the settings only threemf.safe's: `post_process` among them would be a command to run. extra: the print's and
    the material's own values (tuning.slicer_pairs), checked there; here only plain words and numbers of them pass."""
    import threemf          # here: the rest of this file is read without numpy (cli list's infill, choices.py)
    import materials as made
    try:
        # One of the user's (#5525) is its base's profile, with its own values in `extra` over it
        filament = made.base(material)
    except made.MaterialError as e:
        raise SliceError(str(e)) from None
    with tempfile.TemporaryDirectory(prefix=".slice-", dir=os.path.dirname(os.path.abspath(out))) as tmp:
        own, gcode = os.path.join(tmp, "own.ini"), os.path.join(tmp, "plate.gcode")
        with open(own, "w", encoding="utf-8") as f:
            f.writelines("%s = %s\n" % kv for kv in sorted(threemf.safe(settings).items()))
            f.writelines("%s = %s\n" % kv for kv in sorted((extra or {}).items())
                         if re.fullmatch(r"\w+", kv[0]) and re.fullmatch(r"[\w.]+", kv[1]))
        args = [x for p in (profile("printer", printer), profile("print", quality), profile("filament", filament), own)
                for x in ("--load", p)]
        code, output = run(args + ["--dont-arrange", "--export-gcode", "-o", gcode, os.path.abspath(plate)])
        # It also ends with 0 when it wrote nothing ("All objects are outside of the print volume.")
        if code != 0 or not os.path.exists(gcode):
            raise SliceError("slicing failed: " + (" ".join(said(output))[-500:] or "PrusaSlicer gave no reason"))
        found = estimate(gcode)
        if not found["seconds"]:
            raise SliceError("slicing failed: the G-code has no print time in it")
        # Its advice alone, without the heading and the object's name ("plate, plate" for two copies, "plate_1, plate_2" for two models)
        found["warnings"] = [w for w in said(output) if not re.match(r"print warning:|plate(_\d+)?(, plate(_\d+)?)*$", w)]
        os.replace(gcode, out)
    return found
