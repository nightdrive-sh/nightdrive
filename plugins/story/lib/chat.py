"""A story's own Claude conversation (#4117), on the right of Story's window: one per story, kept across closing and
opening the window. It is Tasks' machinery (`tasks chat`, plugins/tasks/lib/chat.py): its turns run without a terminal,
what Claude would run and its auto mode asks about comes to the pane as Allow and Deny, and the conversation is read from
Claude Code's transcript. Story gives it its key (the story's folder), its folder to work in, its name and its rules.

What the session knows of the story comes from the story's .claude/CLAUDE.md, which Claude Code reads in the folder it
works in: made when the story is (projects.new_project) or on its first line here, never written over, so it is the
user's to add to. Hidden (a dot folder), so the tree doesn't list it among the story's files.

    story.py chat can                                     {can, why}: whether there is a Claude to talk to
    story.py -p NAME chat ACTION [OPTION…] [-- TEXT…]    tasks chat ACTION with the story's key; ACTION show, say,
                                                          stop, permit, new; say adds --dir, --name and --system
"""

import json
import os
import re
import shlex
import shutil
import sys
from pathlib import Path

import projects
from projects import CHARACTERS, OVERVIEW, StoryError

sys.path.append(str(Path(__file__).resolve().parents[1] / "app" / "kit"))    # last: the kit has a drafts.py too
import claude_chat  # noqa: E402

TASKS_CLI = Path(claude_chat.TASKS_CLI).resolve()
STORY = Path(__file__).resolve().parents[1] / "bin" / "story"
ACTIONS = claude_chat.ACTIONS
CLAUDE_MD = Path(".claude") / "CLAUDE.md"

GUIDE = """# {name}

This folder is the story {name}, written in Story (Nightdrive's writing app). Read these before you answer about the
story or write any of it:

- `{overview}`: what the story is: its world, its tone, where it starts and where it is going.
- `{characters}/`: a file for each character, named after them: who they are, how they talk, what they want.
- The rest is the story itself, in the order kept in `.story.json` (`story -p {quoted} tree` prints it): a folder is
  a group (a chapter, a day), its own text the file named after it inside, the files in it its scenes and dialogue.

Check what you write against the overview and the characters, and say so when the text goes against them.

## Drafts

What you write for the story goes in as a draft, never straight into the text: `story -p {quoted} draft FILE --title
TITLE` with the text on stdin puts it at the end of the file (`--after-line N`: after its line N), between

    <!-- draft d3: TITLE -->
    …
    <!-- /draft d3 -->

and answers with its id. The user accepts it in Story, whole or a line at a time, or rejects it. A draft is changed
only with `story -p {quoted} draft --replace d3` (its whole new text on stdin); `story -p {quoted} drafts` lists them.
Everything outside a draft's markers is the user's: change none of it unless asked.

## Images

A character's pictures are files beside its file, named after it (`{characters}/Jack.jpg`, `{characters}/Jack 2.png`),
in the order kept in `.story.json`: the first is its main picture. Pictures shown in the text are `![](…)` in it.
`story -p {quoted} images` lists them all, with whose each is and which files show it. Read one with the Read tool
when you are asked how someone or something looks, or about a picture.

Your own rules for this story's Claude can go below.
"""

SYSTEM = """You are the writing helper in Story, Nightdrive's app for writing stories. The user writes {name} in the \
window beside this conversation, and its files are in this folder: .claude/CLAUDE.md says which holds what.

1. Answer about the story from its files. Before you say who a character is or what fits the story, read
   {overview} and the character's file in {characters}/; say which file it comes from when that helps.
2. Write the story's text only when asked, and change none of the user's text unless asked to: everything outside a
   draft's markers is the user's, accepted drafts too.
3. A new file of the story goes in its tree with `story -p {quoted} create TITLE` (--under ID, --after ID: `story
   help`), so the window lists it in its place.
4. What you write for the story goes in as a draft, never straight into its text: `story -p {quoted} draft FILE
   --title TITLE <<'EOF'` … `EOF` (FILE a file's id from `story -p {quoted} tree`; at the file's end, or
   --after-line N). Its id comes back (d3): name it in your reply, where it becomes a link to the draft. The user
   accepts it, whole or a line at a time, or rejects it, in the window. Never write a draft's markers yourself.
5. To change a draft ("edit d3"): `story -p {quoted} draft --replace d3 <<'EOF'` … `EOF`, its whole new text; the
   text around it stays as it is. `story -p {quoted} drafts` lists them; one no longer listed was accepted or
   rejected, and is the user's text now.
6. The story's images (a character's pictures, those shown in its text): `story -p {quoted} images` lists them,
   with whose each is and the files that show it. When asked how someone or something looks, or about a picture,
   look at it with the Read tool, not only at what the text says.
7. Keep replies short, in the language the user writes in."""

PICTURES_MAX = 30     # images named in the system prompt; more are left to `story images`


def key(root):
    return "story:" + str(Path(root).resolve())


def quoted(name):
    """The story's name as a shell takes it"""
    return shlex.quote(name)      # in single quotes: "$5" or a backtick in "…" would be the shell's (#4795)


def guide(name, root):
    """The story's .claude/CLAUDE.md, made when it has none (nor a CLAUDE.md of its own)"""
    root = Path(root)
    path = root / CLAUDE_MD
    if path.exists():
        rewrite_quoted(path, name)
        return path
    if (root / "CLAUDE.md").exists():
        return path
    path.parent.mkdir(exist_ok=True)
    path.write_text(GUIDE.format(name=name, overview=OVERVIEW, characters=CHARACTERS, quoted=quoted(name)),
                    encoding="utf-8")
    return path


def rewrite_quoted(path, name):
    """A story's CLAUDE.md made before #4795 named it in double quotes, where "$5" or a backtick is the shell's: those
    commands get the safe quoting, the rest of the file (maybe the user's) as it was"""
    if re.fullmatch(r"[\w.-]+", name):
        return
    old = "story -p " + json.dumps(name, ensure_ascii=False)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    if old in text:
        path.write_text(text.replace(old, "story -p " + quoted(name)), encoding="utf-8")


def pictures(root):
    """The story's images as the system prompt names them, so Claude knows them without asking (images.py)"""
    import images
    from tree import Tree
    try:
        found = images.everything(Tree(root))
    except (OSError, StoryError):
        return ""
    if not found:
        return ""
    lines = [f"- `{r['path']}`" + (f": {r['title']}'s picture" if r["title"] else "")
             + (f", shown in {', '.join(r['shown_in'])}" if r["shown_in"] else "") for r in found[:PICTURES_MAX]]
    if len(found) > PICTURES_MAX:
        lines.append(f"- … and {len(found) - PICTURES_MAX} more (`story images` lists them all)")
    return "\n\nThe story's images now:\n" + "\n".join(lines)


def system(name, root=None):
    text = SYSTEM.format(name=name, overview=OVERVIEW, characters=CHARACTERS, quoted=quoted(name))
    # The story command of the window's own checkout, which the one on PATH may not be (a checkout being tried)
    found = shutil.which("story")
    run = [] if found and Path(found).resolve() == STORY else [f"by its path, {STORY}"]
    # Stories kept elsewhere (STORIES_DIR, a test's): its sessions don't inherit the window's environment
    if os.environ.get("STORIES_DIR"):
        run.append(f"with STORIES_DIR={shlex.quote(str(projects.ROOT))} before it")
    if run:
        text += "\n8. Run `story` " + " and ".join(run) + "."
    return text + (pictures(root) if root else "")


def argv(name, root, action, rest):
    """tasks chat's command line: OPTION… before the action and the key, TEXT… after"""
    if action not in ACTIONS:
        raise StoryError(f"chat takes {', '.join(ACTIONS)}.")
    if not TASKS_CLI.is_file():
        raise StoryError("Story's Claude runs through Tasks, which isn't here: " + str(TASKS_CLI))
    cut = rest.index("--") if "--" in rest else len(rest)
    options, text = rest[:cut], rest[cut + 1:]
    if action == "say":
        guide(name, root)
        options = ["--dir", str(root), "--name", f"{name} · Story", "--system", system(name, root)] + options
    return [sys.executable, str(TASKS_CLI), "chat"] + options + [action, key(root), "--"] + text


def paste(action, rest):
    """Becomes tasks paste or unpaste, which keeps the file for the message to name (claude_chat.paste_command)"""
    try:
        cmd = claude_chat.paste_command("Story", action, rest)
    except ValueError as e:
        raise StoryError(str(e)) from None
    claude_chat.become(cmd)


def run(name, root, action, rest):
    """Becomes tasks chat: its output and exit status are the command's"""
    cmd = argv(name, root, action, rest)
    os.execv(cmd[0], cmd)
