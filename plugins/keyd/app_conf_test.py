#!/usr/bin/env python3
"""Mac Keyboard Shortcuts' ⌘ letters (#3295): app.conf makes the free ⌘ letters Ctrl in every app, and keyd does it
before Hyprland, so a letter there that the desktop binds would be lost to it. Read the way keyd-application-mapper
reads app.conf (every matching section applies, a later one wins), checks that
- no letter app.conf makes Ctrl is a ⌘ + letter bound in Hyprland (the core's and the plugins' bindings.lua),
- every ⌘⇧ + one of those letters Hyprland binds is kept by a [meta+shift] line in default.conf,
- terminals (the core's TERMINAL_CLASSES) and Nightdrive's own apps keep ⌘ for every one of them.
Zoom (#4149): ⌘ + minus, equal, slash (the keycodes of + and − on Finnish and US layouts) are Ctrl, terminals keep ⌘,
⌘0 stays the desktop's, and default.conf's [meta+alt] keeps ⌘⌥ + each of them for window-width.lua. ⌘⌫ in
Nightdrive's apps is Meta+Backspace, with the plugin and without (#4806). keyd check reads
default.conf and every app.conf line in a throwaway config, never the live one."""
import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from fnmatch import fnmatch

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BINDINGS = [os.path.join(REPO, "config/hypr/bindings.lua")] + glob.glob(os.path.join(REPO, "config/hypr/*.lua")) \
    + glob.glob(os.path.join(REPO, "plugins/*/bindings.lua"))


ZOOM_KEYS = ("minus", "equal", "slash")


def section(conf, name):
    """The lines of [name] in a keyd config."""
    m = re.search(r"^\[" + re.escape(name) + r"\]\n(.*?)(?=^\[|\Z)", conf, re.M | re.S)
    return m.group(1) if m else ""


def parse_app_conf(path):
    """[(class glob, title glob, [binding…])], as keyd-application-mapper's parse_config."""
    config = []
    for line in open(path):
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            cls, _, title = line[1:-1].partition("|")
            config.append((cls, title or "*", []))
        elif line and not line.startswith("#"):
            config[-1][2].append(line)
    return config


def normalize_class(s):
    return re.sub("[^A-Za-z0-9]+", "-", s).strip("-").lower()


def bindings_for(config, cls, title="x"):
    out = {}
    for c, t, lines in config:
        if fnmatch(normalize_class(cls), c) and fnmatch(title, t):
            for line in lines:
                key, _, action = (x.strip() for x in line.partition("="))
                out[key] = action
    return out


def hyprland_super_letters():
    """{(shift?, letter)} of ⌘ + letter binds: mod / p.mod / "SUPER" with only SHIFT besides."""
    found = set()
    pat = re.compile(r'(?:\bmod\s*\.\.\s*"|p\.mod\s*\.\.\s*"|"SUPER)\s*\+\s*(SHIFT\s*\+\s*)?([A-Za-z])"')
    for path in BINDINGS:
        for m in pat.finditer(open(path).read()):
            found.add((bool(m.group(1)), m.group(2).lower()))
    # The core's loop of ⌘ letters sent as Ctrl ({ "", "Z" }, { " SHIFT", "Z" } …)
    core = open(os.path.join(REPO, "config/hypr/bindings.lua")).read()
    for shift, key in re.findall(r'\{ "( SHIFT)?", "([A-Z])" \}', core):
        found.add((bool(shift), key.lower()))
    return found


def terminal_classes():
    core = open(os.path.join(REPO, "config/hypr/bindings.lua")).read()
    block = re.search(r"TERMINAL_CLASSES = \{(.*?)\}\n", core, re.S).group(1)
    return re.findall(r'\["([^"]+)"\]', block)


class AppConfTest(unittest.TestCase):
    def setUp(self):
        self.config = parse_app_conf(os.path.join(HERE, "app.conf"))
        self.default = bindings_for(self.config, "some-app")
        self.letters = sorted(k[len("meta."):] for k, v in self.default.items()
                              if re.fullmatch(r"meta\.[a-z]", k) and v == "C-" + k[-1])

    def test_letters_mapped(self):
        for k in "nopl":
            self.assertIn(k, self.letters)

    def test_no_clash_with_hyprland(self):
        taken = {k for shift, k in hyprland_super_letters() if not shift}
        self.assertEqual(sorted(taken & set(self.letters)), [])

    def test_shift_binds_kept(self):
        conf = open(os.path.join(HERE, "default.conf")).read()
        kept = set(re.findall(r"^([a-z]) = M-S-\1$", conf.split("[meta+shift]", 1)[1], re.M)) if "[meta+shift]" in conf else set()
        needed = {k for shift, k in hyprland_super_letters() if shift and k in self.letters}
        self.assertEqual(sorted(needed - kept), [])

    def test_terminals_and_own_apps_keep_meta(self):
        classes = terminal_classes() + ["sh.nightdrive.floating-tui", "footclient", "org.quickshell"]
        self.assertIn("kitty", classes)
        for cls in classes:
            got = bindings_for(self.config, cls)
            for k in self.letters:
                self.assertEqual(got.get("meta." + k), "M-" + k, f"{cls}: ⌘{k.upper()}")

    def test_zoom_keys(self):
        for k in ZOOM_KEYS:
            self.assertEqual(self.default.get("meta." + k), "C-" + k)
        self.assertNotIn("meta.0", self.default)   # ⌘0: workspace 10
        for cls in terminal_classes() + ["sh.nightdrive.floating-tui", "footclient", "org.quickshell"]:
            got = bindings_for(self.config, cls)
            for k in ZOOM_KEYS:
                self.assertEqual(got.get("meta." + k), "M-" + k, f"{cls}: ⌘ {k}")

    def test_window_width_kept(self):
        # window-width.lua binds SUPER + ALT + minus / plus / equal: [meta+alt] sends each zoom keycode as ⌘⌥ itself
        self.assertIn('"SUPER + ALT + "', open(os.path.join(REPO, "config/hypr/window-width.lua")).read())
        composite = section(open(os.path.join(HERE, "default.conf")).read(), "meta+alt")
        for k in ZOOM_KEYS:
            self.assertIn(f"{k} = M-A-{k}", composite)

    @unittest.skipUnless(shutil.which("keyd"), "keyd not installed")
    def test_keyd_check(self):
        # app.conf's lines as keyd bind would apply them, under their layer, after default.conf
        lines = [line for _, _, ls in self.config for line in ls]
        extra = {}
        for line in lines:
            key, _, action = (x.strip() for x in line.partition("="))
            layer, _, k = key.rpartition(".")
            extra.setdefault(layer or "main", set()).add(f"{k} = {action}")
        # A composite must follow its layers: the layers go first, default.conf's own after
        body = "".join(f"[{layer}]\n" + "\n".join(sorted(b)) + "\n" for layer, b in extra.items() if layer != "main")
        conf = open(os.path.join(HERE, "default.conf")).read().replace("[main]", body + "[main]", 1)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "check.conf")
            with open(path, "w") as f:
                f.write(conf)
            r = subprocess.run(["keyd", "check", path], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("WARNING", r.stdout + r.stderr)

    def test_own_apps_get_cmd_backspace(self):
        # ⌘⌫ in Nightdrive's apps (#4806): Meta+Backspace, which their lists read as "to the trash" and the kit's
        # TextKeys as "to the line's start". The default's ⇧Home + Delete picked the list's first row and trashed it
        for title in ("x", "files", "notes", "tasks"):
            self.assertEqual(bindings_for(self.config, "org.quickshell", title).get("meta.backspace"), "M-backspace", title)
        # bindings.lua sends the same without the plugin, to every Quickshell window, not only Files
        core = open(os.path.join(REPO, "config/hypr/bindings.lua")).read()
        block = core[core.index('hl.bind(mod .. " + BACKSPACE"'):]
        block = block[:block.index("\nend\n")]
        self.assertRegex(block, r'w\.class == "org\.quickshell" and not NIGHTDRIVE_LAYER_HAS_KEYBOARD\(\) then\s+'
                                r'hl\.dispatch\(hl\.dsp\.send_shortcut\(\{ mods = "SUPER", key = "BackSpace" \}\)\)')
        self.assertNotIn('w.title == "Files"', block)

    def test_files_open_keeps_meta(self):
        # The Nautilus extension (nautilus-python/mac-keys.py) opens the selection on Super+O
        self.assertEqual(bindings_for(self.config, "org.gnome.Nautilus").get("meta.o"), "M-o")


if __name__ == "__main__":
    unittest.main()
