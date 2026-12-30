"""The desktop's own code and icons, shared with the page as they are (#4198): Tasks' logic (plugins/tasks/app's
Status.js with its Order.js, Search.js and Nest.js, Kinds.js, NewTask.js), Reader's feeds' order and read marks (FeedOrder.js, ReadMarks.js), Ask Claude's reading of a conversation (config/quickshell's AskClaudeEvents.js,
AskClaudeTools.js, AskClaudeUnsure.js, AskClaudeCards.js: the page's Ask Claude view, #4397), the kit's rule for a
picture named in a message (NamedPictures.js, #6024), Studio's sounds (its
synthrows.js, scope.js, presets.js …, #5727) and the icon font's code points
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
STUDIO_APP = os.path.join(REPO, "plugins/studio/app")
# name in the URL → the desktop's file; the modules' names are the files' own, so an import reads as the QML's does
FILES = {
    "shared/Status.js": os.path.join(TASKS_APP, "Status.js"),
    # What Status.js imports, and the page itself (taskstatus.js): the order, the search, tasks inside others (#6197), what runs in the background (#6345)
    **{f"shared/{n}.js": os.path.join(TASKS_APP, n + ".js") for n in ("Background", "Order", "Search", "Nest")},
    "shared/Kinds.js": os.path.join(TASKS_APP, "Kinds.js"),
    # A line's Markdown as plain words (Status.js's line under a title, Today's reasons, #6200)
    "shared/PlainLine.js": os.path.join(QUICKSHELL, "kit/PlainLine.js"),
    "shared/NewTask.js": os.path.join(TASKS_APP, "NewTask.js"),
    "shared/glyphs.js": os.path.join(QUICKSHELL, "Icons.qml"),
    "shared/AskClaudeEvents.js": os.path.join(QUICKSHELL, "AskClaudeEvents.js"),
    "shared/AskClaudeTools.js": os.path.join(QUICKSHELL, "AskClaudeTools.js"),
    "shared/AskClaudeUnsure.js": os.path.join(QUICKSHELL, "AskClaudeUnsure.js"),
    "shared/AskClaudeCards.js": os.path.join(QUICKSHELL, "AskClaudeCards.js"),
    # Which paths in a text of Claude's are pictures (Ask Claude's thumbnails, namedpics.py, #6024)
    "shared/NamedPictures.js": os.path.join(QUICKSHELL, "kit/NamedPictures.js"),
    # What a task's number in words is, a link to it (web/taskrefs.js, #6058)
    "shared/TaskNumber.js": os.path.join(QUICKSHELL, "kit/TaskNumber.js"),
    # Where a bare web address in text ends (web/weblinks.js, #6206)
    "shared/WebAddress.js": os.path.join(QUICKSHELL, "kit/WebAddress.js"),
    # A code block's text without its list's indent (web/markdown.js, #6216)
    "shared/CodeBlock.js": os.path.join(QUICKSHELL, "kit/CodeBlock.js"),
    # Reader's feeds' order and its read marks (the Reader view, #5420)
    "shared/FeedOrder.js": os.path.join(READER_APP, "FeedOrder.js"),
    "shared/ReadMarks.js": os.path.join(READER_APP, "ReadMarks.js"),
    # A place's opening hours in words, where on the map, which services come first, the traffic's disturbances' words, a route's places and charge, and a suggested stop's words (the Maps view, #6020; the map itself is mapsfiles.py's)
    **{f"shared/{n}.js": os.path.join(REPO, "plugins/maps/app", n + ".js") for n in ("Charge", "Hours", "MapMath", "ServiceKinds", "Stops", "Suggest", "TrafficInfo")},
    # Studio's sounds in its own words, curves and presets (the Studio view's Control, #5727)
    **{f"shared/{n}.js": os.path.join(STUDIO_APP, n + ".js")
       for n in ("synthrows", "wavesteps", "scope", "curvehandles", "presets", "fm_presets", "sampled",
                 "knobwords", "effects", "mix", "pieces")},
}
PRAGMA = re.compile(r"^\.pragma library\s*$", re.M)
# QML's import of another library beside it; only a plain file name, which is one of FILES (served beside it)
IMPORT = re.compile(r'^\.import\s+"([A-Za-z0-9_]+\.js)"\s+as\s+([A-Za-z_$][\w$]*)\s*$', re.M)
# A top-level declaration: at the start of a line, unindented (a function's own are indented)
TOP = re.compile(r"^(?:function|(const|var|let))\s+([A-Za-z_$][\w$]*)(.*)$", re.M)
# What may stand in a declaration's line before the next name of the same one: a text, a bracket, a comma and a name
STEP = re.compile(r""""(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|//.*|[(\[{]|[)\]}]|,\s*([A-Za-z_$][\w$]*)\s*(?==[^=>])""")
GLYPH = re.compile(r'^\s*"([a-z0-9-]+)":\s*(\d+),?\s*$', re.M)


def available():
    """{name: path} of the shared files this checkout has (Tasks is a plugin: without it, none of its own)"""
    return {n: p for n, p in FILES.items() if os.path.isfile(p)}


def top_names(source):
    """The names a library declares at its top level, each once: `var A = 6, B = 3` is two. A name left out would be
    undefined in the page where the window has a value, and its sums NaN without a word"""
    names = []
    for kind, name, rest in TOP.findall(source):
        names.append(name)
        depth = 0
        for m in STEP.finditer(rest) if kind else ():
            if m[0].startswith("//"):
                break
            if m[0] in "([{":
                depth += 1
            elif m[0] in ")]}":
                depth -= 1
            elif m[1] and depth == 0:
                names.append(m[1])
    return list(dict.fromkeys(names))


def module(source):
    """A QML JavaScript library's text as an ES module"""
    names = top_names(source)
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
