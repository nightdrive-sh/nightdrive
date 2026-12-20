"""Home Assistant's scripts and automations, read, written and deleted through its config API (#5553): Claude's
home_assistant_scripts, _automations, _script_save, _automation_save, _script_delete and _automation_delete.

    home-assistant scripts|automations [--search TEXT]   the list, [{id, entity, name, state, last}] (id: the config's,
                                                          which the others take; null for one made in YAML outside
                                                          the UI's files, which can't be read or written here)
    home-assistant scripts|automations ID                one's config, {id, entity, name, config}
    home-assistant script|automation save ID CONFIG      creates it, or replaces the one with that id; CONFIG is its
                                                          JSON (what the UI's "Edit in YAML" shows, as JSON)
        --check                                           changes nothing: the card's rows, {Script, Is, When, Does}
        --before                                          changes nothing: {was} for the undo, its config now as JSON
                                                          or "none"
    home-assistant script|automation delete ID [--check|--before]
    home-assistant script|automation restore ID WAS      the undo: WAS back (a --before's), or none deletes it

Home Assistant reloads its scripts or automations itself after a write (the config API's own hook), and checks the
config: its answer to a bad one ("Message malformed: …") is what Claude reads. Only an admin's token may use the API.

Claude's calls (NIGHTDRIVE_MCP=1) keep to Access as home_assistant_set's do, as a script it writes could otherwise be
run to do what set refuses: without the unlock choice a config that would unlock, open or disarm (lib/opens.py) isn't
saved; without the automations choice one that turns an automation on or off isn't, and an existing automation isn't
replaced or deleted, which could stop one that guards (a leak alarm) as turning it off would; without the presence
choice nothing that sets whether anyone is home. restore, the user's undo, puts back what was there, whatever it does.
"""
import json
import re
import time
import urllib.error
import urllib.parse

import describe
import opens
import reach
from claude_access import THEIRS, WHERE, allowed
from client import Client, die

KINDS = ("script", "automation")
# A config's id as Claude may give it: a script's is its entity's object id (script.vacuum_rooms), an automation's
# whatever the UI made (a number) or Claude chose. No dash first, as it would read as an option
ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,99}")
SCRIPT_ID = re.compile(r"[a-z0-9_]{1,100}")
WAIT = (0.25, 0.5, 1, 1.5)   # s between looks for the entity after a write: the reload it starts may still run
NONE = "none"


def path(kind, key):
    return f"/api/config/{kind}/config/{urllib.parse.quote(key, safe='')}"


def api(c, method, url, body=None):
    """A config API call; Home Assistant's own message when it refuses one (a config it can't take, a non-admin)"""
    try:
        return c.call(method, url, body)
    except urllib.error.HTTPError as e:
        try:
            said = json.loads(e.read().decode() or "{}").get("message", "")
        except (ValueError, AttributeError, OSError):
            said = ""
        e.close()
        if e.code == 401:
            die("Home Assistant lets only an admin's token change or read scripts and automations: make the token as "
                "an admin (HA › Profile › Security) and run the plugin's installer again")
        if e.code == 400:
            die(f"Home Assistant didn't take it: {said or e.reason}")
        raise


def check_id(kind, key):
    if not (SCRIPT_ID if kind == "script" else ID).fullmatch(key):
        die(f"{key!r} isn't a {kind}'s id: " + ("lowercase letters, digits and _ (its entity is script.ID)"
                                                if kind == "script" else "letters, digits, _ and -"))


def states_of(c, kind):
    got = c.call("GET", "/api/states")
    return [s for s in got if isinstance(s, dict) and str(s.get("entity_id", "")).startswith(kind + ".")]


def key_of(kind, s):
    """The config's id of an entity: a script's object id, an automation's id attribute (None for YAML without)"""
    if kind == "script":
        return s["entity_id"].partition(".")[2]
    key = s.get("attributes", {}).get("id")
    return key if isinstance(key, str) and key else None


def entity(c, kind, key):
    """The entity a config's id has now, or None"""
    return next((s for s in states_of(c, kind) if key_of(kind, s) == key), None)


def listing(c, kind, search=""):
    out = []
    for s in states_of(c, kind):
        a = s.get("attributes", {})
        e = {"id": key_of(kind, s), "entity": s["entity_id"], "name": a.get("friendly_name") or s["entity_id"],
             "state": s.get("state", "")}
        if a.get("last_triggered"):
            e["last"] = a["last_triggered"]
        out.append(e)
    if search:
        out = [e for e in out if any(search.casefold() in str(e[k] or "").casefold() for k in ("name", "id", "entity"))]
    return sorted(out, key=lambda e: e["name"].casefold())


def read(c, kind, key):
    """The config with that id, None when there is none (or it's in YAML outside the UI's files)"""
    try:
        got = c.call("GET", path(kind, key))
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 404:
            return None
        if e.code == 401:
            api(c, "GET", path(kind, key))   # says it in words
        raise
    return got if isinstance(got, dict) else None


def show(c, kind, key):
    check_id(kind, key)
    cfg = read(c, kind, key)
    if cfg is None:
        die(f"Home Assistant has no {kind} {key} in the UI's {kind}s.yaml (one made in YAML elsewhere can't be read "
            f"here): home_assistant_{kind}s lists them")
    s = entity(c, kind, key)
    print(json.dumps({"id": key, "entity": s["entity_id"] if s else None,
                      "name": cfg.get("alias") or (s or {}).get("attributes", {}).get("friendly_name") or key,
                      "config": cfg}, ensure_ascii=False))


def parse(kind, text):
    """The config Claude gave, checked for its shape: Home Assistant says the rest"""
    try:
        cfg = json.loads(text) if isinstance(text, str) else text
    except ValueError as e:
        die(f"The {kind}'s config isn't JSON: {e}")
    if not isinstance(cfg, dict):
        die(f"The {kind}'s config is an object: {{\"alias\": …, " +
            ('"sequence": [...]}' if kind == "script" else '"triggers": [...], "actions": [...]}'))
    if "use_blueprint" in cfg:
        die(f"A {kind} from a blueprint isn't written here: what it does can't be read. Write its steps instead")
    if opens.actions_of(kind, cfg) is None:
        die(f"The {kind} has no " + ("sequence" if kind == "script" else "actions") + ": a list of steps")
    if kind == "automation" and not (cfg.get("triggers") or cfg.get("trigger")):
        die("The automation has no triggers: what starts it")
    return cfg


def refusal(c, kind, cfg):
    """Why Access doesn't let Claude save this config, in words for Claude; None when it does"""
    if not allowed("unlock"):
        hits = sorted(set(opens.in_config(c, kind, cfg) or []))
        if hits:
            return (f"The {kind} wasn't saved: it may open, unlock or disarm {', '.join(hits)}, and {WHERE} lets "
                    f"Claude only lock, close and arm. {THEIRS}")
    calls = []
    opens.calls_in(opens.actions_of(kind, cfg), calls)
    if not allowed("automations") and reach.switches_automation(calls):
        return (f"The {kind} wasn't saved: it may turn an automation on or off, which {WHERE} keeps from Claude, so "
                f"one that guards (a leak alarm) keeps working. {THEIRS}")
    if not allowed("presence"):
        said = reach.presence_hits(c, cfg) + [s for s in reach.services(calls) if reach.asks_anything(s)]
        if said:
            return (f"The {kind} wasn't saved: {', '.join(said)} may tell whether anyone is home or where someone "
                    f"is, which {WHERE} keeps from Claude. {THEIRS}")
    return None


def guarded(kind, key, now):
    """An existing automation replaced or deleted is one turned off, as far as Access's automations choice goes"""
    if kind == "automation" and now is not None and not allowed("automations"):
        die(f"Automation {key} ({now.get('alias') or key}) wasn't changed: {WHERE} lets Claude make new automations "
            "but not change or delete one, as that could stop one that guards (a leak alarm). The user can turn on "
            f"Turn automations on or off there, or change it in Home Assistant. {THEIRS}")


def card(kind, key, cfg, now, verb):
    out = {kind.capitalize(): (cfg or now or {}).get("alias") or key}
    if verb == "save":
        out["Is"] = f"replaces “{now.get('alias') or key}”" if now is not None else "new"
        out.update(describe.rows(kind, cfg))
    else:
        out.update(describe.rows(kind, now))
    print(json.dumps(out, ensure_ascii=False))


def written(c, kind, key, cfg, created):
    """What Claude reads after a write: the entity it is now, once Home Assistant's reload has it"""
    s = entity(c, kind, key)
    for pause in WAIT:
        if s:
            break
        time.sleep(pause)
        s = entity(c, kind, key)
    out = {"id": key, "entity": s["entity_id"] if s else None,
           "name": cfg.get("alias") or (s or {}).get("attributes", {}).get("friendly_name") or key, "created": created}
    if s:
        out["state"] = s.get("state", "")
    print(json.dumps(out, ensure_ascii=False))


def save(c, kind, key, text, mode=None):
    check_id(kind, key)
    cfg = parse(kind, text)
    now = read(c, kind, key)
    if mode == "--before":
        print(json.dumps({"was": json.dumps(now, ensure_ascii=False) if now is not None else NONE}))
        return
    no = refusal(c, kind, cfg)
    if no:
        die(no)
    guarded(kind, key, now)
    if mode == "--check":
        card(kind, key, cfg, now, "save")
        return
    api(c, "POST", path(kind, key), cfg)
    written(c, kind, key, cfg, now is None)


def delete(c, kind, key, mode=None):
    check_id(kind, key)
    now = read(c, kind, key)
    if now is None:
        die(f"Home Assistant has no {kind} {key} in the UI's {kind}s.yaml: home_assistant_{kind}s lists them")
    if mode == "--before":
        print(json.dumps({"was": json.dumps(now, ensure_ascii=False)}))
        return
    guarded(kind, key, now)
    if mode == "--check":
        card(kind, key, None, now, "delete")
        return
    s = entity(c, kind, key)
    api(c, "DELETE", path(kind, key))
    print(json.dumps({"id": key, "entity": s["entity_id"] if s else None, "name": now.get("alias") or key},
                     ensure_ascii=False))


def restore(c, kind, key, was):
    """The undo of a save or a delete: the config that was there back, or none deletes the one made"""
    check_id(kind, key)
    if was == NONE:
        try:
            c.call("DELETE", path(kind, key))
        except urllib.error.HTTPError as e:
            e.close()
            if e.code != 404:   # gone already: what the undo wanted
                raise
        print(json.dumps({"id": key, "deleted": True}))
        return
    # What was there goes back as it was, whatever it is (a blueprint's, one without a trigger): not Claude's input,
    # so parse()'s checks would only lose it
    try:
        cfg = json.loads(was)
    except ValueError:
        cfg = None
    if not isinstance(cfg, dict):
        die(f"The {kind} {key} to put back isn't a config")
    api(c, "POST", path(kind, key), cfg)
    written(c, kind, key, cfg, False)


def main(a):
    """bin/home-assistant's scripts, automations, script and automation commands (a[0] is one of them)"""
    if a[0] in ("scripts", "automations"):
        kind, rest = a[0][:-1], a[1:]
        if rest[:1] == ["--search"] and len(rest) == 2:
            print(json.dumps(listing(Client(), kind, rest[1]), ensure_ascii=False))
        elif not rest:
            print(json.dumps(listing(Client(), kind), ensure_ascii=False))
        elif len(rest) == 1 and not rest[0].startswith("-"):
            show(Client(), kind, rest[0])
        else:
            return False
        return True
    kind, verb, rest = a[0], a[1] if len(a) > 1 else "", a[2:]
    if verb == "save" and len(rest) in (2, 3) and rest[2:] in ([], ["--check"], ["--before"]):
        save(Client(), kind, rest[0], rest[1], rest[2] if len(rest) == 3 else None)
    elif verb == "delete" and len(rest) in (1, 2) and rest[1:] in ([], ["--check"], ["--before"]):
        delete(Client(), kind, rest[0], rest[1] if len(rest) == 2 else None)
    elif verb == "restore" and len(rest) == 2:
        restore(Client(), kind, rest[0], rest[1])
    else:
        return False
    return True
