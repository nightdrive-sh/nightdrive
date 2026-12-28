"""The window's JavaScript (app/Status.js and what it imports) as one script, for the tests that run it under Node:
`.pragma library` and `.import` are QML's alone, so the pragma goes and each library imported becomes an object by the
name it is imported as (Order, Search, Nest), as QML has it. The files named are at the top level: shown(), Nest.nest()."""

import json
import re
import shutil
import subprocess
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
NODE = shutil.which("node")
IMPORT = re.compile(r'^\.import "(\w+\.js)" as (\w+)$', re.M)
TOP = re.compile(r"^(?:function|const|let|var) (\w+)", re.M)


def script(*names):
    """The files' text with what they import before them, each library once"""
    parts, had = [], {}

    def read(name):
        src = (APP / name).read_text(encoding="utf-8").replace(".pragma library", "")
        for file, alias in IMPORT.findall(src):
            if alias in had:
                if had[alias] != file:
                    raise ValueError(f"{alias} is both {had[alias]} and {file}")
                continue
            had[alias] = file
            lib = read(file)
            parts.append(f"const {alias} = (() => {{\n{lib}\nreturn {{ {', '.join(TOP.findall(lib))} }}\n}})()\n")
        return IMPORT.sub("", src)

    own = [read(n) for n in names]
    return "\n".join(parts + own)


def status(calls):
    """Each [function, args…] of app/Status.js, or of a file it imports (Nest.nest), run under Node: their results in order"""
    prog = script("Status.js") + "\nconst calls = " + json.dumps(calls) + ";\n" \
        + "process.stdout.write(JSON.stringify(calls.map(c => eval(c[0])(...c.slice(1)))))\n"
    p = subprocess.run([NODE, "-"], input=prog, capture_output=True, text=True, timeout=30)
    if p.returncode:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)
