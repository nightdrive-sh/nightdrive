#!/usr/bin/env python3
"""A made-up library with Claude beside it (#5403), for pictures of the pane in a test window, where there is no Claude:
what it said and what it proposed are written as a conversation would have left them.

    chat_fixture.py HOME     run in the test window's own home before the window: nightdrive testwin -- bash -c
                             'python3 -I …/chat_fixture.py "$HOME" && NIGHTDRIVE_CLAUDE=/bin/true exec qs -p …/app'

Two prints, a shelf bracket and a pipe hook; a conversation about the bracket (a question, Claude's answer and a card
that changes its material, infill and copies), one about both together (a plate in PETG), and one about the hook
that proposes a PLA+ from a filament's label (#5527). A conversation's key has
its prints' folders' inodes (model_chat.since), so this runs in the home the window has, not copied into it.
"""
import json
import os
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shapes  # noqa: E402
import threemf  # noqa: E402

COMMAND = os.path.join(os.path.dirname(HERE), "bin", "nightforge")


def forge(env, *args, stdin=None, chat=None):
    e = dict(env, **({"NIGHTDRIVE_CHAT": chat} if chat else {}))
    out = subprocess.run([COMMAND, *args], env=e, capture_output=True, text=True, input=stdin or "", check=True).stdout
    return json.loads(out) if out.strip()[:1] in "{[" else out


def said(home, key, lines):
    """A conversation as Claude Code leaves it: its session in Tasks' chats.json, its transcript among Claude's"""
    sid = str(uuid.uuid4())
    chats = os.path.join(home, ".config/nightdrive/tasks/chats.json")
    os.makedirs(os.path.dirname(chats), exist_ok=True)
    kept = {}
    if os.path.exists(chats):
        with open(chats, encoding="utf-8") as f:
            kept = json.load(f)
    kept[key] = {"session": sid}
    with open(chats, "w", encoding="utf-8") as f:
        json.dump(kept, f)
    folder = os.path.join(home, ".claude/projects/-forge-fixture")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, sid + ".jsonl"), "w", encoding="utf-8") as f:
        for role, text in lines:
            content = text if role == "user" else [{"type": "text", "text": text}]
            f.write(json.dumps({"type": role, "message": {"role": role, "content": content}}) + "\n")


def build(home):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "NIGHTDRIVE_"))}
    env.update(HOME=home)
    # An L-shaped bracket, drawn standing as its designer did, and a hook's base
    bracket = shapes.profile([(0, 0), (60, 0), (60, 6), (8, 6), (8, 60), (0, 60)], 30)
    shapes.write_stl(os.path.join(home, "shelf_bracket.stl"), bracket)
    threemf.write(os.path.join(home, "pipe_hook.3mf"), shapes.box(30, 20, 10).on_bed(), [(0, 0)])
    hook = forge(env, "add", os.path.join(home, "pipe_hook.3mf"), "--name", "Pipe hook", "--json")["id"]
    shelf = forge(env, "add", os.path.join(home, "shelf_bracket.stl"), "--name", "Shelf bracket", "--json")["id"]

    one = forge(env, "chat", "open", "--json", shelf)
    said(home, one["key"], [
        ("user", "Will PLA hold a shelf of books with two of these?"),
        ("assistant", "Not for long: PLA creeps under a steady load, and books are one. PETG bends before it breaks and "
                      "holds better. Print it lying on its side, so the layers run along the arm and not across the corner "
                      "where it would split, with 40 % infill. Two fit on the bed at once.")])
    forge(env, "chat", "propose", chat=one["key"], stdin=json.dumps({"changes": [
        {"model": 1, "material": "petg", "infill": 40, "copies": 2,
         "why": "PETG for a steady load, denser for the corner that carries it"}]}))

    both = forge(env, "chat", "open", "--json", hook, shelf)
    said(home, both["key"], [
        ("user", "Can these go on one plate?"),
        ("assistant", "Yes: both fit on the bed with room to spare, and PETG suits them both. Print them together.")])
    forge(env, "chat", "propose", chat=both["key"], stdin=json.dumps({"changes": [
        {"model": next(i["n"] for i in both["items"] if i["name"] == "Pipe hook"), "material": "petg"}],
        "together": {"material": "petg", "why": "one plate, about two hours"}}))

    # A material of the user's own from a filament's label (#5527): its values picked inside the label's ranges
    plus = forge(env, "chat", "open", "--json", hook)
    said(home, plus["key"], [
        ("user", "Make PLA+ settings, 230–250 temperature, print speed 40–100 mm/s"),
        ("assistant", "A PLA+ made from PLA: nozzle 240 °C, the middle of 230–250, and the first layer 5 ° hotter as "
                      "PLA's is. A print speed isn't a material's setting, so its top went in as the most flow: 100 mm/s "
                      "at 0.2 mm layers is about 7.9 mm³/s, which holds it no faster. The lowest, 40 mm/s, can't be kept.")])
    forge(env, "chat", "material", chat=plus["key"], stdin=json.dumps({
        "action": "new", "name": "PLA+", "from": "pla", "settings": {"nozzle": 240, "max_volumetric_speed": 7.9},
        "why": "From the label: 230–250 °C, up to 100 mm/s"}))
    return {"hook": hook, "shelf": shelf, "one": one["id"], "both": both["id"], "plus": plus["id"]}


if __name__ == "__main__":
    print(json.dumps(build(sys.argv[1])))
