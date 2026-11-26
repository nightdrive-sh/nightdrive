"""Which printer is the default here (Dashboard #3684): the memory of choices and the rule, without CUPS or the network,
so the tests (choose_test.py) give it the printers and the Wi-Fi. service.py applies the answer, and
`nightdrive printers default NAME` (send.set_default) adds a choice.

The memory, ~/.local/state/nightdrive/printers.json:
  {"networks": {SSID: PRINTER}, "recent": [PRINTER, …]}   PRINTER = {"uuid", "dnssd_name", "name"}
networks is the printer chosen last on each Wi-Fi, recent the printers chosen, the latest first. A printer is known by
its UUID and its mDNS name, never its address: DHCP and a new router may change that, the printer stays the same.

The rule, for the printers visible now (choose):
1. on a Wi-Fi, the one chosen on it, if it is here (the key is the SSID: a new router with the same name still matches);
2. else the one chosen most recently of those here: a cable ("Wired connection 1" is the same everywhere) and a Wi-Fi
   seen for the first time get only this;
3. else the only printer here;
4. else none: the default stays as CUPS has it.
What is visible never depends on the memory: this only picks among the printers CUPS found."""
import json
import os
import tempfile

RECENT = 8  # printers kept in the recent list: more than anyone moves between


def memory_path():
    base = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(base, "nightdrive", "printers.json")


def load(path=None):
    """The memory, empty when there is none yet or it can't be read (a broken file is no reason not to print)."""
    try:
        with open(path or memory_path()) as f:
            got = json.load(f)
    except (OSError, ValueError):
        got = {}
    if not isinstance(got, dict):
        got = {}
    networks = got.get("networks") if isinstance(got.get("networks"), dict) else {}
    recent = [p for p in got.get("recent", []) if isinstance(p, dict)] if isinstance(got.get("recent"), list) else []
    return {"networks": {k: v for k, v in networks.items() if isinstance(v, dict)}, "recent": recent}


def save(memory, path=None):
    """Written whole and renamed in place: service.py may read it at the same moment."""
    path = path or memory_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".printers-")
    with os.fdopen(fd, "w") as f:
        json.dump(memory, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def identity(printer):
    """What the memory keeps of a printer (one of cups.printers())."""
    return {"uuid": printer.get("uuid"), "dnssd_name": printer.get("dnssd_name"), "name": printer.get("name")}


def same(known, printer):
    """Whether a remembered printer is this one. The UUID decides when both have it: a new printer of the same model
    may announce the old one's name. Without it, the mDNS name, and last the queue's name (a USB printer's)."""
    if known.get("uuid") and printer.get("uuid"):
        return known["uuid"].casefold() == printer["uuid"].casefold()
    if known.get("dnssd_name") and printer.get("dnssd_name"):
        return known["dnssd_name"].casefold() == printer["dnssd_name"].casefold()
    return bool(known.get("name")) and known.get("name") == printer.get("name")


def find(known, printers):
    """The printer of printers that a remembered one is, or None."""
    return next((p for p in printers if same(known, p)), None) if known else None


def choose(ssid, printers, memory):
    """(printer, why) by the rule above: the printer (one of printers) or None, and why as a word for the state file:
    "network", "recent", "only" or None."""
    if ssid:
        got = find(memory["networks"].get(ssid), printers)
        if got:
            return got, "network"
    for known in memory["recent"]:
        got = find(known, printers)
        if got:
            return got, "recent"
    if len(printers) == 1:
        return printers[0], "only"
    return None, None


def remember(memory, ssid, printer):
    """The memory after a person chose printer here: it becomes this Wi-Fi's (none for a cable) and the most recent."""
    me = identity(printer)
    recent = [me] + [p for p in memory["recent"] if not same(p, printer)]
    networks = dict(memory["networks"])
    if ssid:
        networks[ssid] = me
    return {"networks": networks, "recent": recent[:RECENT]}
