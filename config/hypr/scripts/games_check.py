"""What `games check` found of each game on this machine (#5924): the results kept, their words, and the command. The
running of a game is games_check_run.py's.

A result is plays (its window drew a moving picture), opens (a window that stayed, its picture still: a menu, a
launcher, a dialog) or fails, with a reason:
  no-start   Steam didn't start it (it asks for something, an error, or never got to it)
  no-window  its processes ran and no window came
  crash      it ended by itself with an error
  exit       it ended by itself without one
  blank      its window stayed one colour
cause is a guess at what a failure is about, from what it printed and what it ships with: steam, anti-cheat, fex,
graphics, proton, controller, or unknown.

Kept per machine (~/.local/state/nightdrive/games-check.json, never synced): the same game may play on one computer and
fail on another. The last picture of each game's window is beside it, in games-check/."""

import json
import os
import re
import sys

REASONS = {"no-start": "Steam didn't start it", "no-window": "no window came", "crash": "it crashed",
           "exit": "it closed by itself", "blank": "its window stayed blank"}
LABELS = {"plays": "Plays", "opens": "Opens", "fails": "Fails"}
CAUSES = (("fex", re.compile(r"\bFEX\w*\b.*(error|fail|unhandled|abort)|Illegal instruction|SIGILL", re.I)),
          ("graphics", re.compile(r"vkCreate\w+.*(fail|error)|VK_ERROR|No (Vulkan|adapters|DXGI)|device lost|"
                                  r"Failed to (create|initialize).*(D3D|Direct3D|DXGI|Vulkan|OpenGL|graphics)", re.I)),
          ("controller", re.compile(r"(controller|gamepad|joystick|hidraw|xinput).*(error|fail|required)", re.I)),
          ("proton", re.compile(r"\bwine\b.*(err|unhandled|could not)|Unhandled (page fault|exception)|proton:.*error|"
                                r"\bProtonFixes\b.*error|wineserver.*(crash|abort)", re.I)))


def state_dir():
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive")


def state_file():
    return os.path.join(state_dir(), "games-check.json")


def picture_file(game_id):
    return os.path.join(state_dir(), "games-check", re.sub(r"[^\w.-]", "-", game_id) + ".png")


def load():
    """{game id: result}; {} when nothing was checked, or the file can't be read."""
    try:
        with open(state_file(), encoding="utf-8") as f:
            games = json.load(f).get("games")
    except (OSError, ValueError, AttributeError):
        return {}
    return {k: v for k, v in games.items() if isinstance(v, dict) and v.get("result") in LABELS} \
        if isinstance(games, dict) else {}


def save(result):
    """Keeps one game's result, in the place of its last one."""
    games = load()
    games[result["id"]] = result
    path = state_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"games": games}, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def cause(result, output, asks=""):
    """What a failure is about: a guess. What Steam said comes first, then what the game ships with, then its output."""
    if result["result"] != "fails":
        return ""
    if asks or result["reason"] == "no-start":
        return "steam"
    if result.get("anticheat"):
        return "anti-cheat"
    text = "\n".join(output)
    return next((name for name, pattern in CAUSES if pattern.search(text)), "unknown")


def why(r):
    """A failure's reason in a few words, "" for the others."""
    return REASONS.get(r.get("reason"), "why isn't known") if r["result"] == "fails" else ""


def words(r):
    """A result in a line: "Fails: it crashed (exit code 5)"."""
    line = LABELS[r["result"]]
    if r["result"] == "fails":
        line += ": " + why(r)
        if r.get("detail"):
            line += f" ({r['detail']})"
        if r.get("cause") not in (None, "", "unknown"):
            line += f", likely {r['cause']}"
    elif r["result"] == "opens":
        line += f": {r['detail']}" if r.get("detail") else ", its picture still" if r.get("pictures", 1) else ", but no picture of its window could be taken"
    return line


def add_to(games):
    """Each game's last result as its check, for the cards and the lists; none for one not checked."""
    results = load()
    for g in games:
        r = results.get(g["id"])
        if r:
            g["check"] = {"result": r["result"], "label": LABELS[r["result"]], "text": words(r),
                          "why": why(r), "checked": r.get("checked", "")}
    return games


def report(as_json, games):
    """The results of the games installed here, and which of Steam's haven't been checked."""
    results = load()
    here = [g for g in games if g["state"] == "installed"]
    found = [results[g["id"]] for g in here if g["id"] in results]
    missing = [{"id": g["id"], "name": g["name"]} for g in here if g["source"] == "steam" and g["id"] not in results]
    if as_json:
        print(json.dumps({"machine": os.uname().machine, "results": found, "unchecked": missing}, ensure_ascii=False))
        return 0
    for r in found:
        print(f"{r['name']:<32} {words(r)}  [{r.get('runs_on') or 'native'}, {r.get('checked', '')[:10]}]")
    for g in missing:
        print(f"{g['name']:<32} not checked")
    if missing or not found:
        print("games check --all starts each of Steam's games for a moment and closes it; games check GAME one of them",
              file=sys.stderr)
    return 0


def pick(names, games):
    """The games named by id, appid or name (any case). Raises ValueError with what to say for one that can't be run."""
    out = []
    for n in names:
        g = next((g for g in games if n.casefold() in (g["id"].casefold(), g["name"].casefold(),
                                                       g["id"].split(":", 1)[1].casefold())), None)
        if not g:
            raise ValueError(f"No such game: {n} (games list shows them)")
        if g["source"] != "steam":
            raise ValueError(f"{g['name']} isn't Steam's: only its games are checked")
        if g["state"] != "installed":
            raise ValueError(f"{g['name']} isn't installed yet")
        if g not in out:
            out.append(g)
    return out


def main(args, as_json, games):
    """`games check [--json] [--all | GAME…]`: without a game nothing starts, only the results show."""
    everything = "--all" in args
    names = [a for a in args if a != "--all"]
    if any(n.startswith("-") for n in names) or (everything and names):
        return 2
    if not everything and not names:
        return report(as_json, games)
    try:
        chosen = [g for g in games if g["source"] == "steam" and g["state"] == "installed"] if everything \
            else pick(names, games)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    if not chosen:
        print("Steam has no games installed here", file=sys.stderr)
        return 1
    import games_check_run      # only a run needs it: Games lists every 5 s
    return games_check_run.run(chosen, as_json)
