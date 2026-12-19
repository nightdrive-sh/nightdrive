"""The web kit in step with the QML kit (#5512; config/companion/kit/README.md):
- Companion's colours (web/app.css :root) and the web demos' (docs/demos/kit/desk.css) are Theme.qml's defaults, role by
  role, for every role both have;
- Companion's text sizes (--fs-*) are Theme.size's, each a pixel larger (read at arm's length on a touch screen);
- every web twin says which kit parts it stands for ("Web kit: …" in its first lines), the README's table lists the same
  files with the same parts, and each part named is in the kit (config/quickshell/kit/<Part>.qml or .js).

    .github/ci/check.py --test config/companion/kit/webkit_test.py
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "../../.."))
WEB = os.path.join(REPO, "config/companion/web")
KIT = os.path.join(REPO, "config/quickshell/kit")
THEME = os.path.join(REPO, "config/quickshell/Theme.qml")
DESK = os.path.join(REPO, "docs/demos/kit/desk.css")
TOUCH_PX = 1        # Companion's text a pixel larger than the desktop's (app.css)
MARK = re.compile(r"Web kit: ([A-Za-z0-9., ]+?)\s*(?:\(|\*/|$)", re.M)
HEAD_LINES = 12     # the marker is in a twin's first lines


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def theme_colours():
    """{role: "#rrggbb"}: Theme.qml's defaults (what the theme leaves alone, or its fallback)"""
    return {m[1]: m[2].lower() for m in
            re.finditer(r'readonly property color (\w+):\s+(?:c\.\w+\s*\|\|\s*)?"(#[0-9a-fA-F]{6})"', read(THEME))}


def theme_sizes():
    return {m[1]: int(m[2]) for m in re.finditer(r"readonly property int (\w+): t\.px\((\d+)\)", read(THEME))}


def css_vars(path):
    """{name: value} of a stylesheet's first :root"""
    root = re.search(r":root\s*\{(.*?)\n\}", read(path), re.S)[1]
    root = re.sub(r"/\*.*?\*/", "", root, flags=re.S)
    return {m[1]: m[2].strip().lower() for m in re.finditer(r"--([\w-]+):\s*([^;]+);", root)}


def parts(text):
    return {p.strip() for p in text.split(",") if p.strip()}


def marked():
    """{web file: {kit parts}} from the twins' own markers"""
    out = {}
    for name in sorted(os.listdir(WEB)):
        if not name.endswith((".js", ".css")):
            continue
        text = read(os.path.join(WEB, name))
        for m in MARK.finditer(text):
            if text.count("\n", 0, m.start()) < HEAD_LINES or name.endswith(".css"):
                out.setdefault(name, set()).update(parts(m[1]))
    return out


def tabled():
    """{web file: {kit parts}} from the README's table of twins: | `Part`, `Part` | `file.js` … |"""
    out = {}
    for line in read(os.path.join(HERE, "README.md")).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) < 3 or not cells[1].startswith("`"):
            continue
        kit = set(re.findall(r"`(\w+)(?:\.js)?`", cells[0]))
        for f in re.findall(r"`([\w]+\.(?:js|css))", cells[1]):
            out.setdefault(f, set()).update(kit)
    return out


class WebKitTest(unittest.TestCase):
    def test_colours_are_themes(self):
        theme = theme_colours()
        self.assertIn("primary", theme)
        for path in (os.path.join(WEB, "app.css"), DESK):
            css = css_vars(path)
            shared = sorted(set(theme) & set(css))
            self.assertGreaterEqual(len(shared), 10, path)      # bg, card, sel, text, accent, primary …
            for role in shared:
                self.assertEqual(css[role], theme[role], f"{os.path.basename(path)} --{role} vs Theme.{role}")

    def test_sizes_are_themes_a_pixel_larger(self):
        theme, css = theme_sizes(), css_vars(os.path.join(WEB, "app.css"))
        sizes = {k[3:]: v for k, v in css.items() if k.startswith("fs-")}
        self.assertGreaterEqual(len(sizes), 7)
        for role, value in sizes.items():
            self.assertIn(role, theme, f"--fs-{role} has no Theme.size.{role}")
            self.assertEqual(value, f"{theme[role] + TOUCH_PX}px", f"--fs-{role} vs Theme.size.{role}")

    def test_twins_marked_listed_and_in_the_kit(self):
        mine, listed = marked(), tabled()
        self.assertGreaterEqual(len(listed), 5)
        self.assertEqual(mine, listed, "the twins' 'Web kit:' markers and README.md's table differ")
        for f, kit in listed.items():
            self.assertTrue(os.path.isfile(os.path.join(WEB, f)), f)
            for part in kit:
                self.assertTrue(any(os.path.isfile(os.path.join(KIT, part + ext)) for ext in (".qml", ".js")),
                                f"{f}: {part} isn't a part of config/quickshell/kit")


if __name__ == "__main__":
    unittest.main()
