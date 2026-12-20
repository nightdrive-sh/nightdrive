#!/usr/bin/env python3
"""A made-up library with Claude beside it (#5403), for pictures of the pane in a test window, where there is no Claude:
what it said and what it proposed are written as a conversation would have left them.

    chat_fixture.py HOME     run in the test window's own home before the window: nightdrive testwin -- bash -c
                             'python3 -I …/chat_fixture.py "$HOME" && NIGHTDRIVE_CLAUDE=/bin/true exec qs -p …/app'

Two prints, a shelf bracket and a pipe hook; a conversation about the bracket (a question, Claude's answer and a card
that changes its material, infill and copies), one about both together (a plate in PETG), and one about the hook
that proposes a PLA+ from a filament's label (#5527); a horse stable's, made smaller for toy horses (#5493); and a corner bracket's, with Claude's card that makes the
left-hand one beside it (#5494); a split clicker's, joined again (#5495); a lighthouse too tall for the bed, cut in two
with the top in another colour (#5496). A conversation's key has
its prints' folders' inodes (model_chat.since), so this runs in the home the window has, not copied into it.
"""
import contextlib
import json
import os
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh  # noqa: E402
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
    import pwd
    if os.path.realpath(home) == os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir):
        sys.exit("chat_fixture.py: a test window's throwaway home, never your own")
    # Forge's settings as they come: testwin copies the user's shared settings for the look, and their own materials
    # with them, where a PLA+ of theirs would refuse the fixture's
    with contextlib.suppress(FileNotFoundError):
        os.remove(os.path.join(home, ".config/nightdrive/settings/forge.json"))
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
    stable = scaled(home, env)
    corner = mirrored(home, env)
    clicker = joined(home, env)
    lighthouse = cutting(home, env)
    pasted(home, env, one["id"])
    return {"hook": hook, "shelf": shelf, "one": one["id"], "both": both["id"], "plus": plus["id"], "stable": stable,
            "corner": corner, "clicker": clicker, "lighthouse": lighthouse}


def scaled(home, env):
    """A stable's front with its door, 180 × 40 × 200 mm, and Claude's card that makes it fit toy horses (#5493)"""
    front = shapes.profile([(0, 0), (50, 0), (50, 160), (130, 160), (130, 0), (180, 0), (180, 200), (0, 200)], 40)
    shapes.write_stl(os.path.join(home, "horse_stable.stl"), front)
    stable = forge(env, "add", os.path.join(home, "horse_stable.stl"), "--name", "Horse stable", "--json")["id"]
    chat = forge(env, "chat", "open", "--json", stable)
    said(home, chat["key"], [
        ("user", "This is probably too big for Schleich horses, can you make it fit?"),
        ("assistant", "It is: its door is 160 mm high. A Schleich horse is roughly 11 cm tall and 15 cm long, so a door "
                      "about 13 cm high leaves its ears room. At 80 % the door is 128 mm and the stable 144 mm wide, "
                      "which also fits two horses side by side. Its walls stay over 3 mm, so it prints as well as now.")])
    forge(env, "chat", "propose", chat=chat["key"], stdin=json.dumps({"changes": [
        {"model": 1, "scale": 80, "why": "a door about 13 cm high for a Schleich horse"}]}))
    return stable


def mirrored(home, env):
    """A corner bracket for a shelf's right end, 60 × 40 × 30 mm, and Claude's card that makes the left one (#5494)"""
    m = mesh.join([shapes.box(60, 8, 8), shapes.box(8, 40, 8), shapes.box(8, 8, 30)])
    shapes.write_stl(os.path.join(home, "corner_bracket.stl"), m)
    corner = forge(env, "add", os.path.join(home, "corner_bracket.stl"), "--name", "Corner bracket, right", "--json")["id"]
    chat = forge(env, "chat", "open", "--json", corner)
    said(home, chat["key"], [
        ("user", "I need one for the left end of the shelf too"),
        ("assistant", "This one is for the right end. Mirrored left to "
                      "right it is the left-hand one, the same size and strength. It would be a print of its own beside "
                      "this one, which stays as it is.")])
    forge(env, "chat", "propose", chat=chat["key"], stdin=json.dumps({"changes": [
        {"model": 1, "mirror": "x", "new_print": "Corner bracket, left", "why": "for the shelf's left end"}]}))
    return corner


def joined(home, env):
    """A clicker split into its base and key caps, and Claude's card that puts it back together (#5495): the parts'
    ids, the group's conversation's"""
    caps = [shapes.box(10, 10, 6, at=(70 + 14 * i, 5, 0)) for i in range(4)]
    shapes.write_stl(os.path.join(home, "clicker.stl"), mesh.join([shapes.box(60, 20, 10), *caps]))
    whole = forge(env, "add", os.path.join(home, "clicker.stl"), "--name", "Fidget clicker", "--json")["id"]
    parts = [x["id"] for x in forge(env, "split", whole, "--part", "Base=1", "--part", "Key cap=2", "--json")["prints"]]
    chat = forge(env, "chat", "open", "--json", *parts)
    said(home, chat["key"], [
        ("user", "One colour after all: put it back together"),
        ("assistant", "Joined, the base and its four caps go back where the clicker had them, as one print in PLA. The "
                      "parts go to the trash, so the group is gone.")])
    forge(env, "chat", "join", chat=chat["key"], stdin=json.dumps({"models": [1, 2], "why": "one colour, one print"}))
    return parts


def cutting(home, env):
    """A lighthouse 336 mm tall, over the bed's 250 and too long to lie across it, and Claude's card that cuts it standing
    where both halves fit, its top in PETG for another colour (#5496). Needs PrusaSlicer, whose cut it is: without it,
    the lighthouse alone"""
    shape = [(0, 0), (90, 0), (78, 150), (70, 150), (70, 160), (75, 160), (75, 175), (66, 175), (66, 235), (72, 235),
             (72, 245), (45, 280), (18, 245), (18, 235), (24, 235), (24, 175), (15, 175), (15, 160), (20, 160), (20, 150),
             (12, 150)]
    shapes.write_stl(os.path.join(home, "lighthouse.stl"), shapes.profile([(x, z * 1.2) for x, z in shape], 60))
    lighthouse = forge(env, "add", os.path.join(home, "lighthouse.stl"), "--name", "Lighthouse", "--json")["id"]
    chat = forge(env, "chat", "open", "--json", lighthouse)
    said(home, chat["key"], [
        ("user", "It's too tall for my printer. Can you cut it so it fits, with the lantern part in white?"),
        ("assistant", "It is 336 mm tall and the bed takes 250, so Forge would print it smaller. Cut standing at 178 mm, "
                      "just under the gallery, both halves fit at full size: the tower 178 mm and the lantern 158 mm, "
                      "which stands on its cut face. The lantern is in PETG, your white.")])
    with contextlib.suppress(subprocess.CalledProcessError):
        forge(env, "chat", "cut", chat=chat["key"], stdin=json.dumps({
            "model": 1, "axis": "z", "at": 178, "down": "bottom", "why": "under the gallery: both halves fit at full size",
            "parts": [{"name": "Lighthouse tower"}, {"name": "Lighthouse lantern", "material": "petg"}]}))
    return lighthouse


def pasted(home, env, chat):
    """A made-up photo pasted under each field and not sent yet (#5528): kept as `chat paste` keeps it, and the fields'
    drafts as the window leaves them (AppDraft): the shelf's conversation's, and the design's before a template is
    begun (its conversation's key is "")"""
    photo = os.path.join(home, "shelf-wall.png")
    subprocess.run(["magick", "-size", "640x400", "gradient:#8a8f94-#5d6166",
                    "-fill", "#a0744a", "-draw", "rectangle 70,170 570,196",
                    "-fill", "#3a3d40", "-draw", "rectangle 110,196 124,262", "-draw", "rectangle 516,196 530,262",
                    "-fill", "#d8d2c4", "-draw", "rectangle 150,96 190,170", "-draw", "rectangle 196,110 232,170",
                    "-fill", "#6d8fb0", "-draw", "rectangle 238,88 276,170", photo], check=True)
    kit = os.path.join(HERE, "..", "..", "..", "config", "quickshell", "kit", "drafts.py")
    for where, name, text in (([chat], "forge-models", "Will two of these hold this shelf?"),
                              (["design", "-"], "forge", "A bracket like these, 20 mm wider")):
        files = forge(env, *(["chat"] if where != ["design", "-"] else ["design", "chat", "-"]), "paste", "--json", "--",
                      photo)["pasted"]
        key = where[0] if name == "forge-models" else ""
        subprocess.run([sys.executable, kit, name, "keep", "fixture"], env=env, check=True, text=True,
                       input=json.dumps({"drafts": {key: {"text": text, "files": files}}, "outbox": {}}))


if __name__ == "__main__":
    print(json.dumps(build(sys.argv[1])))
