"""The desktop's own code and icons, shared with the page as they are (#4198): Tasks' logic (plugins/tasks/app's
Status.js, Kinds.js, NewTask.js), Reader's feeds' order and read marks (FeedOrder.js, ReadMarks.js), Ask Claude's reading of a conversation (config/quickshell's AskClaudeEvents.js,
AskClaudeTools.js, AskClaudeUnsure.js, AskClaudeCards.js: the page's Ask Claude view, #4397) and the icon font's code points
(config/quickshell/Icons.qml), so the page orders, names and reads things as the window does without a copy to keep
in step.

They are QML's JavaScript (`.pragma library`, functions at the top level), which a browser can't import. The page gets
each as an ES module, served under shared/: the pragma line left out, a `.import "X.js" as Y` line made an
`import * as Y from "./X.js"` of the shared file beside it, and an `export { … }` of its top-level names added.
Icons.qml becomes `export const glyphs = {name: code point}` for the lucide font (webfiles.py serves it as fonts/lucide).
The text is made from the file each time it is asked for (they are small) and hashed as served for the app's copy
(webfiles.py), so a change to the desktop's file is a new version of the page as well.
"""
import json
import os
import re

# This checkout, or one given (COMPANION_SHARED_FROM: a copy of Companion apart from the repo, as the iOS app's
# simulator tests run it, beside Tasks' files)
REPO = os.environ.get("COMPANION_SHARED_FROM") or \
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
TASKS_APP = os.path.join(REPO, "plugins/tasks/app")
QUICKSHELL = os.path.join(REPO, "config/quickshell")
READER_APP = os.path.join(REPO, "plugins/reader/app")
# name in the URL → the desktop's file; the modules' names are the files' own, so an import reads as the QML's does
FILES = {
    "shared/Status.js": os.path.join(TASKS_APP, "Status.js"),
    "shared/Kinds.js": os.path.join(TASKS_APP, "Kinds.js"),
    "shared/NewTask.js": os.path.join(TASKS_APP, "NewTask.js"),
    "shared/glyphs.js": os.path.join(QUICKSHELL, "Icons.qml"),
    "shared/AskClaudeEvents.js": os.path.join(QUICKSHELL, "AskClaudeEvents.js"),
    "shared/AskClaudeTools.js": os.path.join(QUICKSHELL, "AskClaudeTools.js"),
    "shared/AskClaudeUnsure.js": os.path.join(QUICKSHELL, "AskClaudeUnsure.js"),
    "shared/AskClaudeCards.js": os.path.join(QUICKSHELL, "AskClaudeCards.js"),
    # Reader's feeds' order and its read marks (the Reader view, #5420)
    "shared/FeedOrder.js": os.path.join(READER_APP, "FeedOrder.js"),
    "shared/ReadMarks.js": os.path.join(READER_APP, "ReadMarks.js"),
}
PRAGMA = re.compile(r"^\.pragma library\s*$", re.M)
# QML's import of another library beside it; only a plain file name, which is one of FILES (served beside it)
IMPORT = re.compile(r'^\.import\s+"([A-Za-z0-9_]+\.js)"\s+as\s+([A-Za-z_$][\w$]*)\s*$', re.M)
# A top-level declaration: at the start of a line, unindented (a function's own are indented)
TOP = re.compile(r"^(?:function|const|var|let)\s+([A-Za-z_$][\w$]*)", re.M)
GLYPH = re.compile(r'^\s*"([a-z0-9-]+)":\s*(\d+),?\s*$', re.M)


def available():
    """{name: path} of the shared files this checkout has (Tasks is a plugin: without it, none of its own)"""
    return {n: p for n, p in FILES.items() if os.path.isfile(p)}


def module(source):
    """A QML JavaScript library's text as an ES module"""
    names = list(dict.fromkeys(TOP.findall(source)))
    source = IMPORT.sub(lambda m: f'import * as {m[2]} from "./{m[1]}";', source)
    return PRAGMA.sub("// .pragma library: an ES module here (Companion's lib/sharedjs.py)", source, count=1) \
        + "\nexport { " + ", ".join(names) + " };\n"


def glyphs(source):
    """Icons.qml's map as a module: the font's code point by name"""
    found = {name: int(code) for name, code in GLYPH.findall(source)}
    return ("// Icons.qml's code points for the lucide font, as the desktop's (Companion's lib/sharedjs.py)\n"
            "export const glyphs = " + json.dumps(found, separators=(",", ":")) + ";\n")


def served(name):
    """The bytes the page gets for a shared file, or None when there is no such file"""
    path = available().get(name)
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        source = f.read()
    return (glyphs(source) if name == "shared/glyphs.js" else module(source)).encode("utf-8")
