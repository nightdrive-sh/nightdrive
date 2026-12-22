"""Forge's part of demo-home.py's made-up home (#5675): a library of prints in ~/Prints, each a model drawn here in
OpenSCAD (none of anyone's own), sliced and with a made-up history. The first is the N█ of the top bar's corner in 3D,
its shape read from Bar.qml, standing on a plinth so that it prints without supports.

No printer is involved: `demo_forge.py serve HOME` runs plugins/forge/lib/fake_octoprint.py on this computer with the
logo's print under way at 43 % (`--idle`: free, for a page whose Print works), until Ctrl+C, and prints the two
variables that lead Forge to it.

The README pictures:
  forge.jpg       a print's page, with serve --idle: testwin at 1200x780, scale 2, --fill HOME -- env FORGE_OCTOPRINT_URL=… FORGE_OCTOPRINT_KEY=…
                  qs -p plugins/forge/app, then `testwin ipc NAME call forge open nightdrive-logo`; resized to 1600x1040
  forge-library.jpg  the same without the ipc call, the logo's print under way
  forge-menu.jpg  the top bar's menu, in the sandbox with the same Prints and the server run inside it
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FORGE = REPO / "plugins/forge"
LOGO = "Nightdrive logo"
PORT, KEY = 5675, "fake-key"
DONE, LEFT = 43, 71 * 60            # the print under way: per cent, and the seconds it still takes


def curve(a, b, c, d, steps=6):
    """A cubic Bézier's points after its first."""
    for i in range(1, steps + 1):
        t = i / steps
        yield tuple((1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t * t * r + t ** 3 * s
                    for p, q, r, s in zip(a, b, c, d))


def outline(path):
    """An SVG path of M, H, V, L, C and Z, all absolute (the logo's N), as points."""
    points = []
    for letter, rest in re.findall(r"([MHVLCZ])([^MHVLCZ]*)", path):
        n = [float(x) for x in re.findall(r"-?[\d.]+", rest)]
        if letter == "H":
            points.append((n[0], points[-1][1]))
        elif letter == "V":
            points.append((points[-1][0], n[0]))
        elif letter == "C":
            points += curve(points[-1], n[:2], n[2:4], n[4:6])
        elif letter in "ML":
            points.append(tuple(n))
    return points


def logo():
    """The top bar's N and cursor block, 50 mm tall and standing."""
    bar = (REPO / "config/quickshell/Bar.qml").read_text(encoding="utf-8")
    n = outline(re.search(r' d="(M[^"]+Z)"/>', bar)[1])
    x, y, w, h = map(float, re.search(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', bar).groups())
    left, foot = min(p[0] for p in n), y + h
    points = ",".join("[%.3f,%.3f]" % (px - left, foot - py) for px, py in n)
    # The letters go 1 mm into the plinth: one body with it, and the N's foot, a hair above the block's, has no gap
    return f"""$fn = 64; k = 50 / {h}; deep = 16; wide = {x + w - left} * k;
        module plate(grow) translate([5 - grow, 5 - grow]) offset(r = 4) square([wide + 2 * grow, deep + 2 * grow]);
        translate([5, 5 + deep, 4]) rotate([90, 0, 0]) linear_extrude(deep) scale(k) {{
            polygon([{points}]);
            translate([{x - left}, 0]) square([{w}, {h}]);
        }}
        hull() {{ linear_extrude(4) plate(1); linear_extrude(5) plate(0); }}"""


VASE = """$fn = 96;
module star(r) polygon([for (a = [0:3:357]) let (q = r + 2.6 * cos(8 * a)) [q * cos(a), q * sin(a)]]);
linear_extrude(2) star(26);
linear_extrude(95, twist = 70, scale = 1.35, slices = 60) difference() { star(26); star(24); }"""
COASTER = """$fn = 6; s = 11;
difference() {
    cylinder(d = 96, h = 4);
    translate([0, 0, 1.2]) for (i = [-4:4], j = [-4:4]) let (x = s * (i + j / 2), y = s * j * 0.866)
        if (norm([x, y]) < 37) translate([x, y]) rotate(30) cylinder(d = s * 1.02, h = 4);
}"""
PAWN = """$fn = 96;
rotate_extrude() polygon([[0,0],[15,0],[15,4],[13.5,6],[13.5,8],[10,11],[7.5,16],[6,24],[5.6,31],[10,33.5],[10,35],[6.5,37],[0,37]]);
translate([0, 0, 43.5]) sphere(9);"""
GEAR = """$fn = 72; n = 22;
difference() {
    union() {
        linear_extrude(9) difference() {
            union() { circle(26); for (i = [0:n - 1]) rotate(i * 360 / n) polygon([[25,-2.9],[30.5,-1.4],[30.5,1.4],[25,2.9]]); }
            for (i = [0:5]) rotate(i * 60) translate([15.5, 0]) circle(5.2);
        }
        cylinder(d = 17, h = 15);
    }
    translate([0, 0, -1]) cylinder(d = 8, h = 20);
}"""
CLIP = """$fn = 48;
linear_extrude(12) { difference() { circle(9); circle(6.4); translate([0, -4]) square([20, 8]); } translate([-24, -9]) square([24, 2.8]); }"""

# name, OpenSCAD, material, copies, the prints of it: (days ago, hour, how it came out). The last is the library's first row
MODELS = [
    ("Desk cable clip", CLIP, "petg", 6, [(24, 18, "yes"), (9, 20, "yes")]),
    ("Honeycomb coaster", COASTER, "pla", 4, [(19, 17, "stringy"), (17, 16, "yes")]),
    ("Chess pawn", PAWN, "pla", 8, [(12, 19, "yes")]),
    ("Spare gear", GEAR, "petg", 2, [(6, 21, "yes")]),
    ("Twisted vase", VASE, "pla", 1, [(3, 15, "yes")]),
    (LOGO, logo, "pla", 1, []),
]


def environment(home):
    """The user's own library, settings and keyring are out of it: everything Forge reads is under `home`"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "DBUS_"))}
    return dict(env, HOME=str(home))


def forge(home, *args):
    r = subprocess.run([sys.executable, "-I", str(FORGE / "lib/cli.py"), *args, "--json"], env=environment(home),
                       check=True, capture_output=True, text=True)
    return json.loads(r.stdout)


def build(home, today):
    """Without OpenSCAD and PrusaSlicer (Forge's own needs) the home has no prints."""
    if not (shutil.which("openscad") and shutil.which("prusa-slicer")):
        print("demo_forge: no prints without openscad and prusa-slicer", file=sys.stderr)
        return
    shutil.rmtree(home / "Prints", ignore_errors=True)
    # testwin copies the user's shared settings, their own materials and values among them: Forge's as they come
    settings = home / ".config/nightdrive/settings/forge.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text("{}\n", encoding="utf-8")
    midnight = time.mktime(today.timetuple())
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, scad, material, copies, printed) in enumerate(MODELS):
            source, stl = Path(tmp, "model.scad"), Path(tmp, name + ".stl")
            source.write_text(scad() if callable(scad) else scad, encoding="utf-8")
            subprocess.run(["openscad", "-q", "-o", stl, source], check=True, capture_output=True)
            folder = home / "Prints" / forge(home, "add", str(stl))["id"]
            forge(home, "slice", folder.name, "--material", material, "--copies", str(copies))
            project = folder / "project.json"
            d = json.loads(project.read_text(encoding="utf-8"))
            begun = [int(midnight - ago * 86400 + hour * 3600) for ago, hour, _ in printed]
            d["added"] = begun[0] - 3600 if begun else int(midnight) + i
            project.write_text(json.dumps(d, indent=1) + "\n", encoding="utf-8")
            (folder / "history.jsonl").write_text("".join(json.dumps(
                {"at": at, "material": material, "copies": copies, "seconds": d["slice"]["seconds"], "result": "done",
                 "rating": how}) + "\n" for at, (_, _, how) in zip(begun, printed)))


def serve(home, idle=False):
    """The made-up printer, on this computer only."""
    os.environ["FAKE_OCTOPRINT_SECONDS"] = str(LEFT / (1 - DONE / 100))
    sys.path.insert(0, str(FORGE / "lib"))
    import fake_octoprint as fake
    folder = next(p.parent for p in Path(home, "Prints").glob("*/project.json")
                  if json.loads(p.read_text(encoding="utf-8"))["name"] == LOGO)
    # No picture from it, so that Forge shows the model's own
    server = fake.serve(PORT, KEY, None)
    p, name = fake.Handler.printer, folder.name + ".gcode"
    p.files[name] = (folder / "plate.gcode").read_bytes()
    if not idle:
        p.selected, p.state = name, "Printing"
        p.started = time.time() - fake.JOB_SECONDS * (DONE + 0.3) / 100
    print(f"FORGE_OCTOPRINT_URL=http://127.0.0.1:{server.server_address[1]} FORGE_OCTOPRINT_KEY={KEY}", flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        while True:
            time.sleep(60)


if __name__ == "__main__":
    rest = [a for a in sys.argv[1:] if a != "--idle"]
    if len(rest) != 2 or rest[0] != "serve":
        sys.exit("usage: demo_forge.py serve HOME [--idle]")
    serve(rest[1], "--idle" in sys.argv)
