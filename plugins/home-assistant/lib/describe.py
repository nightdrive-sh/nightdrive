"""A script's or an automation's config in a line or three, for the card the user allows Claude's save on (#5553):
what it does, step by step, and for an automation when and on what condition. The whole config is on the card too
(the tool's argument); this is what a glance takes in."""
import re

from opens import named

MAX = 500   # characters of one row: a long script is cut, its whole config is under it on the card
TEMPLATE_MAX = 60


def cut(text, n=MAX):
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def duration(v):
    """A delay as Home Assistant takes it (seconds, "HH:MM:SS", {minutes: 1}) in words"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = {"seconds": v}
    if isinstance(v, dict):
        parts = [f"{v[k]} {k[:-1] if v[k] == 1 else k}" for k in ("days", "hours", "minutes", "seconds",
                                                                 "milliseconds") if v.get(k)]
        return " ".join(str(p) for p in parts) or "0 seconds"
    return cut(v, TEMPLATE_MAX)


def targets(call):
    ids, other = named(call)
    out = ", ".join(dict.fromkeys(ids))
    return out + (" (by area, device or template)" if other and not out else "")


def step(a):
    """One action in words"""
    if not isinstance(a, dict):
        return cut(a, TEMPLATE_MAX)
    service = a.get("action", a.get("service"))
    if isinstance(service, str):
        on = targets({k: v for k, v in a.items() if k not in ("action", "service")})
        return f"{service} {on}".strip()
    if "delay" in a:
        return "wait " + duration(a["delay"])
    if "wait_template" in a:
        out = "wait until " + cut(a["wait_template"], TEMPLATE_MAX)
        return out + (f" (at most {duration(a['timeout'])})" if a.get("timeout") is not None else "")
    if "wait_for_trigger" in a:
        return "wait for " + triggers(a["wait_for_trigger"])
    if "repeat" in a and isinstance(a["repeat"], dict):
        r = a["repeat"]
        how = (f"for each of {len(r['for_each'])}" if isinstance(r.get("for_each"), list) else
               "for each" if "for_each" in r else f"{r['count']} times" if "count" in r else
               "while" if "while" in r else "until" if "until" in r else "")
        return f"repeat {how}: ({steps(r.get('sequence'))})".replace("repeat :", "repeat:")
    if "choose" in a:
        options = a["choose"] if isinstance(a["choose"], list) else [a["choose"]]
        return f"choose one of {len(options)}" + (" or a default" if a.get("default") else "")
    if "if" in a:
        return f"if …: ({steps(a.get('then'))})" + (f" else ({steps(a.get('else'))})" if a.get("else") else "")
    for key in ("sequence", "parallel"):
        if key in a:
            return ("at once: " if key == "parallel" else "") + f"({steps(a[key])})"
    if isinstance(a.get("scene"), str):
        return "scene " + a["scene"]
    if "condition" in a:
        return "only if " + condition(a)
    if "event" in a:
        return "event " + cut(a["event"], TEMPLATE_MAX)
    if "device_id" in a:
        return f"a {a.get('domain', '')} device: {a.get('type', '')}".replace("a  device", "a device")
    if "variables" in a:
        return "set variables"
    if "stop" in a:
        return "stop"
    return next(iter(a), "")


def steps(actions):
    if actions is None:
        return ""
    actions = actions if isinstance(actions, list) else [actions]
    return ", ".join(s for s in (step(a) for a in actions) if s)


def trigger(t):
    if not isinstance(t, dict):
        return cut(t, TEMPLATE_MAX)
    kind = t.get("trigger", t.get("platform", ""))
    ids = t.get("entity_id")
    ids = ", ".join(ids) if isinstance(ids, list) else ids if isinstance(ids, str) else ""
    if kind == "state":
        to = f" to {t['to']}" if t.get("to") not in (None, "") else ""
        return f"{ids}{' from ' + str(t['from']) if t.get('from') not in (None, '') else ''}{to}".strip() or "a state"
    if kind == "time":
        at = t.get("at")
        return "at " + (", ".join(map(str, at)) if isinstance(at, list) else str(at))
    if kind == "sun":
        return f"at {t.get('event', 'sunset')}" + (f" {t['offset']}" if t.get("offset") else "")
    if kind == "numeric_state":
        bounds = " ".join(f"{k} {t[k]}" for k in ("above", "below") if t.get(k) is not None)
        return f"{ids} {bounds}".strip()
    if kind == "time_pattern":
        return "every " + " ".join(f"{k} {t[k]}" for k in ("hours", "minutes", "seconds") if t.get(k) is not None)
    return f"{kind} {ids}".strip() or "a trigger"


def triggers(ts):
    ts = ts if isinstance(ts, list) else [ts] if ts else []
    return " or ".join(trigger(t) for t in ts)


def condition(c):
    if not isinstance(c, dict):
        return cut(c, TEMPLATE_MAX)   # a template's shorthand
    kind = c.get("condition", "")
    if kind == "state":
        ids = c.get("entity_id")
        return f"{', '.join(ids) if isinstance(ids, list) else ids} is {c.get('state')}"
    if kind == "time":
        return " ".join(f"{k} {c[k]}" for k in ("after", "before") if c.get(k)) or "a time"
    if kind == "template":
        return cut(c.get("value_template", ""), TEMPLATE_MAX)
    return str(kind) or "a condition"


def rows(kind, cfg):
    """The card's rows for a config: {When, Only if, Does} (When and Only if an automation's)"""
    out = {}
    if kind == "automation":
        out["When"] = cut(triggers(cfg.get("triggers", cfg.get("trigger"))) or "never (no trigger)")
        conds = cfg.get("conditions", cfg.get("condition"))
        conds = conds if isinstance(conds, list) else [conds] if conds else []
        if conds:
            out["Only if"] = cut(" and ".join(condition(c) for c in conds))
        actions = cfg.get("actions", cfg.get("action"))
    else:
        actions = cfg.get("sequence")
    out["Does"] = cut(steps(actions)) or "nothing"
    return out
