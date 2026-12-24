#!/usr/bin/env python3
"""Every app's logo, its name with the block cursor at the sidebar's top, is the kit's in size and place (#5898):
`.github/ci/check.py --test config/quickshell/kit/logo_test.py`.

The kit's default was 17 px, and each app set 19 for itself, so a new one that didn't know to (Podcasts, Settings, Today …)
had a smaller logo than Mail. The size and place are AppLook's now (logoSize, logoLeft, logoTop). This reads the apps'
QML: a sidebar sets neither, nor where its rows start under the logo (Settings' were 12 px lower than Inbox's in a small
window), every app is compact at the same width, a logo outside one (AppTitle) no size, an app's name has its wordmark, and an app without a
logo is listed here with the reason."""

# verify-scans: plugins/*/app/**/*.qml config/quickshell/kit/*.qml config/quickshell/kit/Wordmarks.js config/quickshell/kit-example/*.qml config/settings/**/*.qml config/welcome/*.qml
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]

# Apps with a window but no logo, and why
NO_LOGO = {
    "recorder": "one small window with no sidebar",
    "viewer": "the file's name says what the window is (its Sidebar.qml)",
}
# An AppTitle that is a heading, not the logo in its corner, may have a size: file → how it starts
HEADINGS = {
    "config/welcome/TaskList.qml": "24",
    "config/welcome/AccessView.qml": "24",
    "config/welcome/Question.qml": "24",
    "plugins/games/app/shell.qml": "Math.round(c.logoSize * win.k)",     # the whole window grows on a TV
}
# A sidebar that sets where its rows start itself: file → how
ROWS = {
    # The list beside the sidebar has a name only while the sidebar is hidden, and then the same gap
    "plugins/inbox/app/MessageList.qml": "searchShown ? searchTop : c.rowsTop - 2",
    "plugins/notes/app/NoteList.qml": "searchShown ? searchTop : c.rowsTop - 2",
}
# Names drawn as text: the example is no app of its own, so it has no wordmark
NO_WORDMARK = {"Example"}
# What would give a sidebar's logo another size or place. A title's own `y`, `x` can't be set from outside
OWN = {"titleSize", "titleY", "pixelSize", "logoSize", "logoTop", "logoLeft"}


def app_dirs():
    dirs = {p.parent.parent.name: p.parent for p in ROOT.glob("plugins/*/app/shell.qml")}
    dirs |= {"settings": ROOT / "config/settings", "example": ROOT / "config/quickshell/kit-example"}
    return dirs


def qml(folder):
    return [p for p in sorted(folder.rglob("*.qml")) if "kit" not in p.relative_to(folder).parts[:-1]]


def bare(text):
    """The QML without its comments, each as long as before, so places in it hold. Strings are kept (a "//" in one)."""
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*.*?\*/',
                  lambda m: m[0] if m[0][0] == '"' else re.sub(r"[^\n]", " ", m[0]), text, flags=re.S)


def own_properties(text, brace):
    """{name: value} set in the object whose `{` is at brace, not in the objects inside it."""
    depth, flat, i = 0, [], brace
    while i < len(text):
        string = re.compile(r'"(?:\\.|[^"\\\n])*"').match(text, i)
        if string:
            if depth == 1:
                flat.append(string[0])
            i = string.end()
            continue
        ch = text[i]
        if ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                break
        elif depth == 1:
            flat.append(ch)
        i += 1
    return {m[1]: m[2].strip() for m in
            re.finditer(r"(?:^|[;\n])\s*(?:(?:readonly\s+)?property\s+\w+\s+)?([A-Za-z_]\w*)\s*:\s*([^;\n]*)",
                        "".join(flat)[1:])}


def objects(folder, kind):
    """(file, properties) of each `kind { }` in an app, and of each use of a component of its own built on it."""
    texts = {p: bare(p.read_text(encoding="utf-8")) for p in qml(folder)}
    kinds = {kind}
    while True:         # a file whose root is one of them is one too
        more = {p.stem for p, t in texts.items()
                if (m := re.search(r"^([A-Z]\w*)\s*\{", t, re.M)) and m[1] in kinds} - kinds
        if not more:
            break
        kinds |= more
    use = re.compile(r"(?<![\w.])(?:%s)\s*\{" % "|".join(sorted(kinds)))
    for path, text in texts.items():
        for m in use.finditer(text):
            yield path.relative_to(ROOT).as_posix(), own_properties(text, m.end() - 1)


class Logo(unittest.TestCase):
    def test_sidebars_leave_the_logo_to_the_kit(self):
        wrong = [f"{file}: {name}: {props[name]}" for folder in app_dirs().values()
                 for file, props in objects(folder, "AppSidebar") for name in sorted(OWN & props.keys())]
        self.assertEqual(wrong, [], "the logo's size and place are the kit's (AppLook.logoSize …): take these out")

    def test_the_rows_start_at_the_same_line(self):
        wrong = [f"{file}: contentTop: {props['contentTop']}" for folder in app_dirs().values()
                 for file, props in objects(folder, "AppSidebar")
                 if "contentTop" in props and ROWS.get(file) != props["contentTop"]]
        self.assertEqual(wrong, [], "a sidebar's rows start at AppLook.rowsTop by themselves")

    def test_a_small_window_tightens_every_app_at_the_same_width(self):
        """Two apps side by side have their logos and first rows level only if both are compact (AppLook)."""
        for app, folder in app_dirs().items():
            if not any(props.get("title") for _, props in objects(folder, "AppSidebar")):
                continue
            # Each window's own look: Tasks has two
            looks = [m[0] for p in qml(folder) for m in
                     re.finditer(r"\b(?:AppLook|Look) *\{ *id:[^}]*\}", bare(p.read_text(encoding="utf-8")))]
            with self.subTest(app=app):
                self.assertTrue(looks, "no AppLook { id: … } found")
                for look in looks:
                    self.assertRegex(look, r"; compact: \w+\.width < 900 \}$")

    def test_logos_outside_a_sidebar(self):
        wrong = [f"{file}: pixelSize: {props['pixelSize']}"
                 for folder in [*app_dirs().values(), ROOT / "config/welcome"]
                 for file, props in objects(folder, "AppTitle")
                 if "pixelSize" in props and HEADINGS.get(file) != props["pixelSize"]]
        self.assertEqual(wrong, [], "AppTitle has the logo's size by itself")

    def test_every_app_has_the_logo_drawn(self):
        drawn = re.search(r"var files = \{(.*?)\n\}", (HERE / "Wordmarks.js").read_text(), re.S)[1]
        names = set(re.findall(r'"([^"]+)":', drawn)) | NO_WORDMARK
        for app, folder in app_dirs().items():
            titles = [props["title"] for _, props in objects(folder, "AppSidebar") if props.get("title")]
            titles += [props["text"] for _, props in objects(folder, "AppTitle") if props.get("text")]
            titles = {t[1:-1] for t in titles if re.fullmatch(r'"[^"]+"', t)}
            with self.subTest(app=app):
                if app in NO_LOGO:
                    self.assertFalse(titles, f"{app} has a logo now: take it out of NO_LOGO")
                    continue
                self.assertTrue(titles, f"no logo: give its AppSidebar a title, or list {app} in NO_LOGO with the reason")
                self.assertLessEqual(titles, names, "no wordmark: add the name to NAMES in logo/app_wordmark.py and run it")

    def test_the_kit_gives_one_size(self):
        """The parts take AppLook's values, and AppSidebar passes the logo none of its own."""
        look, title, side = (bare((HERE / f).read_text(encoding="utf-8")) for f in ("AppLook.qml", "AppTitle.qml", "AppSidebar.qml"))
        self.assertRegex(look, r"readonly property int logoSize: \d+\s*\n")
        self.assertRegex(title, r"property int pixelSize: c\.logoSize\s*\n")
        logo = own_properties(side, re.search(r"\bAppTitle\s*\{", side).end() - 1)
        self.assertNotIn("pixelSize", logo)
        self.assertEqual(logo.get("x"), "root.c.logoLeft")
        self.assertRegex(side, r'property int contentTop: title !== "" \? c\.rowsTop - \(headed \? 16 : 0\) : ')
        self.assertRegex(side, r"readonly property real titleY: c\.logoTop\s*\n")


if __name__ == "__main__":
    unittest.main()
