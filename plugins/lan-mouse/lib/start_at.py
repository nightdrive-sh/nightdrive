"""When Lan Mouse starts (`lanmouse start-at`, the menu's Start): manually, at login, or at a place (#3992).

At a place is two rules on the signal bus, as the ones Jari made by hand: place.current at the place starts it (on
getting there, and at login there: --login), and place.current going from there stops it. Not place.leave: that is the
phone's too, out for lunch with the computer still on the desk, and told only once when both go (#5790). Lan Mouse made at home grabbed the mouse
at the screen's edge with nothing on the other side, so at work only. The rules are ordinary ones, in Tools › Rules
with the rest, but their ids are kept here, and only those are ever removed: a rule of the user's own about Lan Mouse
stays. At login is the plugin's hyprland.lua, which runs `lanmouse autostart` with the session.

The choice is this machine's (~/.local/state/nightdrive/lan-mouse.json), not synced: it is a machine's own mouse
and keyboard that cross to another computer, and only where that computer is.
"""
import json
import os
import shlex

MODES = ("manual", "login", "place")
MADE = 2                # the rules' making: 2 stops on place.current (1: on place.leave, #5790)


def path(home):
    return os.path.join(home, ".local", "state", "nightdrive", "lan-mouse.json")


def load(home):
    """{mode, place, rules}: manually, with no rules, when there is no choice yet or it can't be read."""
    try:
        with open(path(home)) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    mode = data.get("mode") if data.get("mode") in MODES else "manual"
    place = data.get("place") if mode == "place" and isinstance(data.get("place"), str) else ""
    rules = [r for r in data.get("rules", []) if isinstance(r, str)] if isinstance(data.get("rules"), list) else []
    return {"mode": mode if mode != "place" or place else "manual", "place": place, "rules": rules,
            "made": data.get("made") if isinstance(data.get("made"), int) else 1}


def save(home, choice):
    p = path(home)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(choice, f)
    os.replace(p + ".tmp", p)


def rules_for(place, command):
    """`nightdrive rules add` argvs (after `rules add`) for starting at place and stopping on leaving it. command: the
    lanmouse command's path, which the bus runs without a shell."""
    cond = "place eq " + place
    return [
        ["place.current", "--if", cond, "--login", "--run", shlex.join([command, "start"]),
         "--label", f"Lan Mouse: on at {place}", "--json"],
        ["place.current", "--if", "was eq " + place, "--if", "place ne " + place, "--run", shlex.join([command, "stop"]),
         "--label", f"Lan Mouse: off on leaving {place}", "--json"],
    ]


def parse_choice(arg):
    """`start-at`'s argument: manual, login, or a place's name → (mode, place)."""
    if arg in ("manual", "login"):
        return arg, ""
    if not arg.strip():
        raise ValueError("start-at manual | login | LOCATION")
    return "place", arg.strip()


def apply(home, arg, command, rules):
    """Makes the choice: removes the rules this made before, adds the new ones. rules(args) runs `nightdrive rules …`
    and returns its output (raising on failure), so the tests give their own. Returns the new choice.

    What is saved is always what stands: each rule's id is kept the moment it is added, and the file is written whatever
    happens, so a failure halfway leaves no rule that a later choice wouldn't remove. A place whose rules didn't all get
    made isn't the choice: manually stands then, with the rules that did (removed by the next choice), and the error
    goes on to the caller."""
    mode, place = parse_choice(arg)
    old = load(home)
    kept = []
    for rid in old["rules"]:
        try:
            rules(["remove", rid])
        except RuntimeError as err:
            # Gone already (removed by hand) is fine; anything else keeps it listed, to try again next time
            if "no rule" not in str(err).lower() and "not found" not in str(err).lower():
                kept.append(rid)
    new = {"mode": "manual", "place": "", "rules": kept, "made": MADE}
    try:
        if mode == "place":
            for args in rules_for(place, command):
                out = rules(["add"] + args)
                try:
                    rid = json.loads(out).get("id")
                except (ValueError, AttributeError):
                    rid = None
                if not rid:
                    raise RuntimeError("rules add gave no rule id: " + out.strip()[:200])
                new["rules"].append(rid)
        new["mode"], new["place"] = mode, place
    finally:
        save(home, new)
    return new


def refresh(home, command, rules):
    """At login: the rule that stops it on leaving, made before MADE, is made again. Only that one: the other may be
    starting Lan Mouse at this very login. The new one is kept before the old goes, and an old one that couldn't be
    removed stays third in the list, to try again at the next login."""
    choice = load(home)
    if choice["mode"] != "place" or len(choice["rules"]) < 2:
        return
    if choice["made"] < MADE:
        start, stop = choice["rules"][:2]
        new = json.loads(rules(["add"] + rules_for(choice["place"], command)[1])).get("id")
        if not new:
            raise RuntimeError("rules add gave no rule id")
        choice.update(rules=[start, new, stop], made=MADE)
        save(home, choice)
    for old in choice["rules"][2:]:
        try:
            rules(["remove", old])
        except RuntimeError as err:
            if "no rule" not in str(err).lower() and "not found" not in str(err).lower():
                raise
        choice["rules"].remove(old)
        save(home, choice)
