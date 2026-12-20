"""The conversation in which a template is designed (#4626), beside the model in Forge's window: one per template, kept
across closing the window. It is Tasks' machinery (`tasks chat`, plugins/tasks/lib/chat.py), as Story's is: its turns run
without a terminal, its questions and what it may not run by itself come to the pane, and it works in the template's
folder. Forge gives it its key, its name and its rules.

    design_cli.py chat ID ACTION [OPTION…] [-- TEXT…]    tasks chat ACTION; ACTION show, say, stop, permit, new
    design_cli.py chat - can                             {can, why}: whether there is a Claude to talk to
                                                          say also takes --field NAME=VALUE: what the window's fields have
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

import design
import slicer
import templates
from templates import TemplateError

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(HERE, "..", "app", "kit"))
import claude_chat  # noqa: E402  (after the path above)

TASKS_CLI = claude_chat.TASKS_CLI
NIGHTFORGE = os.path.join(os.path.dirname(HERE), "bin", "nightforge")
STOP_WAIT = 30              # s
STOP_LOOK = 0.5             # s: how often a stopped turn is looked at until it has ended
ACTIONS = claude_chat.ACTIONS
EXAMPLE = "hook"

SYSTEM = """You design 3D models for printing in Forge, Nightdrive's app for 3D printing. The user doesn't know CAD: they say \
what they need, you write it as an OpenSCAD 2021.01 template, and they see it in 3D beside this conversation, with its \
fields to change the sizes by hand. They print it themselves with the window's Print.

How you work:
1. Write the whole template to {folder}/draft.scad with the Write tool, and change it later with Edit, never sed or another command (the user would be asked to allow those, and can't tell what they do), then run `{check}`. It says what is wrong, makes the \
model at each field's limits, slices it and draws it. Look at its picture with Read every time: is it the thing that was \
asked for, the right way up, are the holes where they belong? Then put right what isn't and check again. Only a draft that \
passes reaches the user, so don't stop at one that doesn't.
2. Ask before the first model only for a measure without which it won't fit where it goes (the desk's thickness, a pipe's \
diameter), with AskUserQuestion, at most three questions at once, a few likely values as the options. Assume the rest, make \
fields of it, and say in a line what you assumed. Never ask about what a field already lets them change.
3. Change what was asked and leave the rest as it is: the fields' variable names too, as the window goes by them. What the user \
typed in a field stays, until you change that field's own value: then they see yours.
4. To go back: `{back}` (the version before this one), `{versions}` lists them, `{back} N` takes one.
5. Reply in a line or two, in the language the user writes in, and write the template's name, labels and hints in it too: what \
it is or what changed, what you assumed, and what to check on the first print (a tight fit is a guess until it is printed). \
No code and no file names: they see the model.
6. Say at once when this isn't the way to it: figures, faces, organic and sculpted shapes don't come out of OpenSCAD well, and \
a ready model from the web is better (Forge takes STL, 3MF, OBJ and STEP). What holds a person, a load overhead, mains \
electricity, heat or food isn't safe printed like this: say so, and don't design what someone would be hurt by if it broke.
7. Never print or touch the printer: no `nightforge print`, `pause`, `stop` or the rest (they are refused here). Only the user sees whether the bed is empty. \
Change nothing outside {folder}, and template.scad and versions/ there only through the commands above. Your commands \
run in a sandbox: no network, and they write only in {folder} and the temporary folder.

How a template is written. Line 1 `// its name`, 2 `// what it is, in a sentence`, 3 `// Icon: a Lucide icon's name`, 4 \
`// Print: what a print of it is called`, where {{field}} is a field's value. Optionally line 5 `// Brim: 5` (mm) when it always \
needs one. Then the fields, at most {fields}, most important first: a line `// Label (mm)` or `// Label (a hint)`, together at most {label} letters, and \
under it `name = 5; // [from:step:to]` for a number (limits 0 or more; a whole step means whole numbers) or `name = "text"; // 24` \
for a text, with its longest. No other code among them. Then a line `/* [Hidden] */`, and the rest. Limits are such that every \
value gives a sound model that fits the printer: work out sizes from the fields, and hold them with min() and max().

How it prints: {printer}, bed {x:g} × {y:g} mm, {z:g} mm high, a 0.4 mm nozzle, 0.2 mm layers, {materials}. Draw it the way up it \
is printed, on z = 0, with its widest flat side down; Forge doesn't turn it. Overhangs at most 45° from upright and bridges under \
25 mm, so it needs no supports: a chamfer under a ledge, a teardrop for a hole that lies down. Layers split apart, so what \
bends or carries is printed lying, its layers along the pull. Walls 1.6 mm or more, 4 or more where it carries, inner corners \
rounded. Clearance 0.2 mm for a press fit, 0.4 for what slides, holes 0.3 over the screw. Several parts are laid side by side \
5 mm apart. Parts that join overlap (0.01 mm), and what is cut away goes 1 mm past the surface. $fn 48 to 96, no minkowski: \
the model is made again at each change of a field, in a second or two. Letters in "Liberation Sans:style=Bold". No include, \
use, import or surface: the template is alone where it runs.

One of Forge's own, as an example:

{example}"""


def key(folder):
    """Its folder and the id it was made with: a template asked for again after the first went to the trash has the
    same folder, and would resume the trashed one's conversation (#4789). One begun before there were ids has none."""
    own = design.chat_id(folder)
    return "forge:" + os.path.realpath(folder) + ("#" + own if own else "")


def denied():
    """--deny rules for tasks chat: the printer's commands (cli.DESIGN_CHAT_REFUSES, as rule 7 says) as the session could
    spell them. Denied on every turn, whatever auto mode would allow; cli.py refuses them too in a Forge conversation's
    environment (NIGHTDRIVE_CHAT), however they are spelled (#4789). Both only slow a template written to make Claude
    print: the sandbox (argv's --sandbox) is what holds against it (#4901)."""
    from cli import DESIGN_CHAT_REFUSES
    return [o for run in spellings() for word in DESIGN_CHAT_REFUSES for o in ("--deny", "Bash(%s %s:*)" % (run, word))]


def allowed():
    """--allow rules for tasks chat: its own work, which Claude Code's sandbox would still ask the user about, who can't
    tell what a sed line does (#5529): `nightforge design` (check, back, versions: the folder's own) and sed, which
    Claude reaches for over Edit. A compound command is asked whole when one part is, so `sed -i … && nightforge design
    check NAME | tail` needs both. The sandbox holds them to the folder whatever they say; what isn't in it (an edit
    with Edit or Write outside the folder) is still asked, and denied() still refuses the printer's commands."""
    rules = ["Bash(%s design:*)" % run for run in spellings()] + ["Bash(sed:*)"]
    return [o for rule in rules for o in ("--allow", rule)]


def spellings():
    """nightforge as the session could run it"""
    cli = os.path.join(HERE, "cli.py")
    found = shutil.which("nightforge")          # the link on PATH written out in full (~/.local/bin/nightforge)
    linked = {found} if found and os.path.realpath(found) == os.path.realpath(NIGHTFORGE) else set()
    return sorted({"nightforge", NIGHTFORGE, os.path.realpath(NIGHTFORGE), command(), cli, "python3 " + cli,
                   "python3 -I " + cli} | linked)


def command():
    """nightforge as the session runs it: this checkout's, which the one on PATH may not be (one being tried), and its library
    where that is another than the settings' (a test's): sessions don't inherit the window's environment."""
    found = shutil.which("nightforge")
    run = "nightforge" if found and os.path.realpath(found) == os.path.realpath(NIGHTFORGE) else NIGHTFORGE
    own = os.environ.get("FORGE_LIBRARY")
    return "FORGE_LIBRARY=%s %s" % (shlex.quote(own), shlex.quote(run)) if own else shlex.quote(run)


def system(name, fields=()):
    folder, run = design.folder(name), command()
    x, y, z = slicer.bed()
    with open(os.path.join(templates.FOLDER, EXAMPLE + ".scad"), encoding="utf-8") as f:
        example = f.read()
    import design_check
    text = SYSTEM.format(folder=folder, check="%s design check %s" % (run, name), back="%s design back %s" % (run, name),
                         versions="%s design versions %s" % (run, name), fields=design_check.FIELDS, label=design_check.LABEL, printer=slicer.printer_name(), x=x, y=y, z=z,
                         materials=" or ".join(m.upper() for m in slicer.materials()), example=example)
    # Said, so it doesn't look around first
    text += "\n\nThe folder has %s." % ("draft.scad, the template as it is now: read it before you change it" if design.text(os.path.join(folder, design.DRAFT)) is not None
                                        else "no draft.scad yet: begin with it, there is nothing to look at")
    if fields:
        text += "\n\nIn the window the user has typed these in the fields, in place of the template's own values: %s. What they ask \
now is about the model with them." % json.dumps(templates.pairs(fields), ensure_ascii=False)
    return text


def argv(name, action, rest):
    """tasks chat's command line: OPTION… before the action and the key, TEXT… after"""
    if action not in ACTIONS:
        raise TemplateError("chat takes %s" % ", ".join(ACTIONS))
    if not os.path.isfile(TASKS_CLI):
        raise TemplateError("Forge's Claude runs through Tasks, which isn't here: " + TASKS_CLI)
    folder = design.folder(name)
    cut = rest.index("--") if "--" in rest else len(rest)
    options, words = rest[:cut], rest[cut + 1:]
    fields = [o[len("--field="):] for o in options if o.startswith("--field=")]
    options = [o for o in options if not o.startswith("--field=")]
    if action == "say":
        design.fresh(name)
        called = next(t["name"] for t in templates.own_templates() if t["id"] == name)
        # --sandbox: its commands can't reach the printer, however they are written (#4901)
        options = ["--dir", folder, "--name", called + " · Forge", "--system", system(name, fields), *denied(), "--sandbox", *allowed(), *options]
    return [sys.executable, TASKS_CLI, "chat", *options, action, key(folder), "--", *words]


def run(name, action, rest):
    """Becomes tasks chat: its output and exit status are the command's"""
    cmd = argv(name, action, rest)
    os.execv(cmd[0], cmd)


def stop(name):
    """Its turn, if one runs: the template goes to the trash from under it. Nothing to stop is fine, and no Tasks is
    nothing to stop. One still running after STOP_WAIT, or one it can't tell, is a TemplateError, the template left
    where it is: it may still write there, and a template asked for again at once would have the same folder (#4789,
    #4901). Every conversation of its folder: the .chat that names the one is in the folder, the conversation's to write."""
    if not os.path.isfile(TASKS_CLI):
        return
    base = "forge:" + os.path.realpath(design.folder(name))
    until = time.monotonic() + STOP_WAIT
    for key in busy(base):
        try:
            subprocess.run([sys.executable, TASKS_CLI, "chat", "stop", key], capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=max(1, until - time.monotonic()))
        except subprocess.TimeoutExpired:
            pass
    while busy(base):
        if time.monotonic() >= until:
            raise TemplateError("Claude's turn on it hasn't ended yet: try again in a moment")
        time.sleep(STOP_LOOK)


def busy(base):
    """The keys of the folder's conversations that run a turn or hold commands between turns"""
    try:
        r = subprocess.run([sys.executable, TASKS_CLI, "chat", "--json", "list", base], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=STOP_WAIT)
        chats = json.loads(r.stdout)["chats"] if r.returncode == 0 else None
    except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        chats = None
    if not isinstance(chats, list):
        raise TemplateError("Forge couldn't tell whether Claude still works on it: try again in a moment")
    return [c["key"] for c in chats if (c["key"] == base or c["key"].startswith(base + "#"))
            and (c.get("running") or c.get("background"))]
