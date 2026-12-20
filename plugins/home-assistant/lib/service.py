"""Any Home Assistant service, for what home_assistant_set and _brightness don't do (#5553): Claude's
home_assistant_service, which the user allows on the card each time.

    home-assistant call SERVICE [--data JSON]   calls it (vacuum.send_command, script.turn_on with variables) and prints
                                                {service, changed: [{id, state}], response} (response: what a service
                                                that answers with data gives, weather.get_forecasts)
        --check                                 changes nothing: the card's rows, {Service, Devices, Sets}

Claude's calls keep to Access as home_assistant_set's do: without the unlock choice nothing that would unlock, open or
disarm, directly or through a scene or script it starts (lib/opens.py); without the automations choice no automation
turned on or off; without the presence choice nothing named that says whether anyone is home.
"""
import json
import re
import urllib.error

import opens
from claude_access import THEIRS, WHERE, allowed
from client import Client, die
import reach

SERVICE = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
# Home Assistant's 400 for a service that answers only with data: "Service call requires responses but caller did not
# ask for responses"
NEEDS_RESPONSE = "requires responses"
MAX_NAMED = 12   # devices named on the card; more are counted


def parse(service, data):
    if not SERVICE.fullmatch(service):
        die(f"{service!r} isn't a Home Assistant service: domain.service (vacuum.send_command)")
    try:
        data = json.loads(data) if isinstance(data, str) else (data or {})
    except ValueError as e:
        die(f"The service's data isn't JSON: {e}")
    if not isinstance(data, dict):
        die("The service's data is an object: {\"entity_id\": \"vacuum.robot\", …}")
    # Home Assistant's REST API takes the target's ids among the data; Claude may give them as a target, as YAML does
    target = data.pop("target", None)
    if isinstance(target, dict):
        data = {**target, **data}
    return data


def refusal(c, service, data):
    call = {"action": service, **data}
    if not allowed("unlock"):
        hits, follow = opens.what(c, call)
        for f in follow:
            hits += opens.opens(c, f)
        if hits:
            return (f"{service} wasn't called: it may open, unlock or disarm {', '.join(sorted(set(hits)))}, and "
                    f"{WHERE} lets Claude only lock, close and arm. {THEIRS}")
    if not allowed("automations") and reach.switches_automation([call]):
        return (f"{service} wasn't called: it may turn an automation on or off, and {WHERE} lets Claude run an "
                f"automation but not turn one on or off. {THEIRS}")
    if not allowed("presence"):
        said = reach.presence_hits(c, call) + ([service] if reach.asks_anything(service) else []) \
            + ([service] if service.partition(".")[0] in reach.WHERE else [])
        if said:
            return (f"{service} wasn't called: {', '.join(said)} may tell or set whether anyone is home or where "
                    f"someone is, which {WHERE} keeps from Claude. {THEIRS}")
    return None


def card(c, service, data):
    out = {"Service": service}
    ids = list(dict.fromkeys(opens.named({"data": data})[0]))
    named = []
    for eid in ids[:MAX_NAMED]:
        try:
            s = c.call("GET", "/api/states/" + eid)
            name = s.get("attributes", {}).get("friendly_name") or eid
        except urllib.error.HTTPError as e:
            e.close()
            name = f"{eid} (Home Assistant has no such)"
        named.append(name if name == eid else f"{name} ({eid})")
    if named:
        out["Devices"] = ", ".join(named) + (f" and {len(ids) - MAX_NAMED} more" if len(ids) > MAX_NAMED else "")
    elif any(k in data for k in opens.OTHER_TARGETS):
        out["Devices"] = "by area, device, floor or label: " + ", ".join(k for k in opens.OTHER_TARGETS if k in data)
    if allowed("unlock") and service not in opens.SAFE:
        hits, follow = opens.what(c, {"action": service, **data})
        for f in follow:
            hits += opens.opens(c, f)
        if hits:
            out["Sets"] = ", ".join(sorted(set(hits)))
    print(json.dumps(out, ensure_ascii=False))


def call(c, service, data, check=False):
    data = parse(service, data)
    no = refusal(c, service, data)
    if no:
        die(no)
    if check:
        card(c, service, data)
        return
    url = "/api/services/" + service.replace(".", "/", 1)
    response = None
    try:
        got = c.call("POST", url, data)
    except urllib.error.HTTPError as e:
        said = e.read().decode(errors="replace") if e.code == 400 else ""
        e.close()
        if NEEDS_RESPONSE not in said:
            if e.code == 400:
                die(f"Home Assistant didn't take {service}: {said.strip() or e.reason}")
            raise
        got = c.call("POST", url + "?return_response", data)   # a service that answers only with its data
    if isinstance(got, dict):   # with return_response: {changed_states, service_response}
        response, got = got.get("service_response"), got.get("changed_states", [])
    # A state that says where people are (a person, a phone, a presence sensor) a call changed isn't Claude's to see
    # without the choice
    changed = [{"id": s.get("entity_id"), "state": s.get("state")} for s in got
               if isinstance(s, dict) and (allowed("presence") or not reach.hidden(str(s.get("entity_id")),
                                                                                   s.get("attributes")))] \
        if isinstance(got, list) else []
    out = {"service": service, "changed": changed}
    if response is not None:
        out["response"] = response
    print(json.dumps(out, ensure_ascii=False))


def main(a):
    """bin/home-assistant's call: a is [call, SERVICE, (--data JSON), (--check)]"""
    rest, check = a[1:], "--check" in a[1:]
    rest = [w for w in rest if w != "--check"]
    if len(rest) == 1:
        data = "{}"
    elif len(rest) == 3 and rest[1] == "--data":
        data = rest[2]
    else:
        return False
    call(Client(), rest[0], data, check)
    return True
