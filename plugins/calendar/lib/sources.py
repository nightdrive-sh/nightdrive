#!/usr/bin/env python3
"""Calendar's sources and vdirsyncer's config written from them (README.md › Your calendars).

    sources.py write             write VDIRSYNCER_CONFIG, print its pairs: the CalDAV sources (one a line)
    sources.py names [KIND]      print the sources' names (KIND: caldav, google (caldav too) or ics)
    sources.py list              the sources as JSON: name, kind, read_only
    sources.py any               exit 0 if there is a source to sync, 1 if none (the sync timer's condition)

The CalDAV accounts are Contacts' (~/.config/contacts/accounts.conf, read by Contacts' own lib/config.py): one account
and one app password in the keyring for both apps. Calendar's own calendars.conf adds to them:

    [account icloud]          a Contacts account: options for its calendars (off = yes; read-only = yes for the whole
                              account, which the sync then only downloads, or read-only = Family, Work for those
                              calendars, which Calendar won't add to or delete from)
    [account work]            with type, address and password-cmd: an account of Calendar's own, in Contacts' form
    [google work]             a Google account, read and written over CalDAV with OAuth (google.py signs in):
    address = me@example.com    the account; client-id and client-secret-cmd its OAuth client (the user's own);
    name me@example.com = Work  a calendar's name over Google's (the main one's is the address); read-only,
                                shared and off as an account's
    [ics family]              a calendar read from an address (Google's private ICS address), never written:
    name = Family               the name the window shows, and its colour (color = #4F8FE6)
    url-cmd = secret-tool lookup service nightdrive-calendar ics family

An ICS address is as good as a password (anyone with it reads the calendar), so it comes from a command, as the
passwords do, and never goes in a file. The ICS sources are fetched by feeds.py, not vdirsyncer. A Google account's
token is in the keyring too: google.py copies it to the runtime tmpfs for vdirsyncer, and an account without one there
(not signed in) stays out of vdirsyncer's config, so the sync timer never starts a sign-in in the browser.
"""

import configparser
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

HOME = Path.home()
REPO = Path(__file__).resolve().parents[3]
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "calendar"
CALENDARS = CONFIG_DIR / "calendars.conf"
VDIRSYNCER_CONFIG = CONFIG_DIR / "vdirsyncer"
# The events, a folder per source and calendar in it (vdir: one .ics per event): khal and the window read them here
DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share")) / "calendar"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "calendar"
STATUS_DIR = STATE_DIR / "vdirsyncer"
FEED = "default"    # an ICS source's one calendar folder

ICLOUD_URL = "https://caldav.icloud.com/"
YES = ("yes", "true", "on", "1")
# vdirsyncer's pair and storage names take only letters, digits and _ (Contacts' account names allow - too: their
# source here is named by contacts.pair_name, - as _)
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")


def _contacts_config():
    """Contacts' lib/config.py (its accounts.conf; its files are in every checkout), loaded from its file under a name
    of its own. Not by putting Contacts' lib on sys.path: a module there then shadows Calendar's of the same name, as
    Contacts' settings.py did Calendar's on 16.11. and every reminder check failed (#3309)"""
    spec = importlib.util.spec_from_file_location("contacts_config", REPO / "plugins/contacts/lib/config.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


contacts = _contacts_config()


def own():
    """calendars.conf's sections as {section: values}; a missing file is none"""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(CALENDARS)
    return {s: parser[s] for s in parser.sections()}


def caldav_url(values, extra):
    """The account's CalDAV address, or None: a Google account isn't CalDAV here but vdirsyncer's google_calendar
    storage, with its OAuth token (google_token)"""
    kind = values.get("type")
    if kind == "icloud":
        return ICLOUD_URL
    if kind == "carddav":
        return extra.get("caldav-url") or values.get("caldav-url")
    return None


def read_only(value):
    """read-only's value: (the whole account, [calendar names]); yes is the account, a list of names those calendars"""
    value = (value or "").strip()
    if value.lower() in YES:
        return True, []
    if value.lower() in ("", "no", "false", "off", "0"):
        return False, []
    return False, [n.strip().lower() for n in value.split(",") if n.strip()]


def caldav(name, values, extra):
    """A CalDAV source, or None when it has no CalDAV address or is off"""
    url = caldav_url(values, extra)
    if not url or extra.get("off", "").lower() in YES:
        return None
    whole, some = read_only(extra.get("read-only"))
    # shared: the calendars others see (family, a colleague's), in the same form; Claude's calendar_add asks for them
    shared, shared_some = read_only(extra.get("shared"))
    return {"name": name, "kind": "caldav", "url": url, "user": values["address"], "password_cmd": values["password-cmd"],
            "read_only": whole, "read_only_calendars": some, "shared": shared, "shared_calendars": shared_some}


def google(name, values):
    """A [google NAME] source, or None when it is off. Its titles: {collection: name} from `name COLLECTION = …`"""
    if values.get("off", "").lower() in YES:
        return None
    whole, some = read_only(values.get("read-only"))
    shared, shared_some = read_only(values.get("shared"))
    titles = {k[5:].strip(): v for k, v in values.items() if k.startswith("name ")}
    return {"name": name, "kind": "caldav", "google": True, "user": values["address"],
            "client_id": values["client-id"], "client_secret_cmd": values["client-secret-cmd"], "titles": titles,
            "read_only": whole, "read_only_calendars": some, "shared": shared, "shared_calendars": shared_some}


def google_token(name):
    """Where vdirsyncer finds the account's token (google.py: copied there from the keyring for each sync)"""
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(base) / f"nightdrive/calendar/google-{name}.json"


def sources():
    """[{name, kind: caldav|ics, read_only, …}] in order: Contacts' accounts, then calendars.conf's own"""
    sections = own()
    found = []
    try:
        theirs = contacts.accounts() if contacts.ACCOUNTS.exists() else []
    except SystemExit as e:  # a broken accounts.conf is Contacts' to report; Calendar goes on with its own
        print(f"calendar: Contacts' accounts left out: {e}", file=sys.stderr)
        theirs = []
    names = {name for name, _ in theirs}
    for name, values in theirs:
        s = caldav(contacts.pair_name(name), values, sections.get(f"account {name}", {}))
        if s:
            found.append(s)
    for section, values in sections.items():
        kind, _, name = section.partition(" ")
        problem = None
        if not NAME_RE.match(name) and not (kind == "account" and name in names):  # a Contacts account's own -
            problem = "the name takes only a-z, 0-9 and _"
        elif kind == "google":
            if not all(values.get(k) for k in ("address", "client-id", "client-secret-cmd")):
                problem = "a google account needs address, client-id and client-secret-cmd"
            elif google(name, values):
                found.append(google(name, values))
        elif kind == "ics":
            if not values.get("url-cmd"):
                problem = "an ics calendar needs url-cmd"
            else:
                found.append({"name": name, "kind": "ics", "url_cmd": values["url-cmd"], "read_only": True,
                              "title": values.get("name", name), "color": values.get("color", "")})
        elif kind == "account" and name not in names:
            if not (values.get("address") and values.get("password-cmd") and caldav_url(values, values)):
                problem = "an account of its own needs type (icloud, or carddav with caldav-url), address and password-cmd"
            elif caldav(name, values, values):
                found.append(caldav(name, values, values))
        elif kind != "account":
            problem = "a section is [account NAME], [google NAME] or [ics NAME]"
        if problem:
            sys.exit(f"{CALENDARS}: [{section}]: {problem}")
    # An ICS calendar may share its name with a Google account while `calendar google` moves it over (google_move.py):
    # its folder is DATA_DIR/NAME/default, the account's calendars the others there (calendars.py)
    return found


def command(cmd):
    return json.dumps(["command", "sh", "-c", cmd])


def pair(s):
    """A CalDAV source's pair and storages, as vdirsyncer's config text"""
    name = s["name"]
    if s.get("google"):
        remote = (f'type = "google_calendar"\ntoken_file = {json.dumps(str(google_token(name)))}\n'
                  f'client_id = {json.dumps(s["client_id"])}\nclient_secret.fetch = {command(s["client_secret_cmd"])}\n'
                  'item_types = ["VEVENT"]')
    else:
        remote = (f'type = "caldav"\nurl = {json.dumps(s["url"])}\nusername = {json.dumps(s["user"])}\n'
                  f'password.fetch = {command(s["password_cmd"])}\n'
                  # Only events: iCloud lists its old Reminders lists as calendars too (Tasks is apart)
                  'item_types = ["VEVENT"]')
    if s["read_only"]:
        remote += "\nread_only = true"
    return f"""
[pair {name}]
a = "{name}_remote"
b = "{name}_local"
collections = ["from a"]
# An event changed on both sides between two syncs is the server's: an edit here (calendar edit) syncs at once, and the
# editor writes nothing over a change a sync brought (change.py's was), so this loses only an edit made offline that the
# phone also changed before the next sync. calendar edit's note says so when its sync didn't go through (#4740)
conflict_resolution = "a wins"
metadata = ["displayname", "color"]

[storage {name}_remote]
{remote}

[storage {name}_local]
type = "filesystem"
path = {json.dumps(str(DATA_DIR / name))}
fileext = ".ics"
"""


def write():
    found = sources()
    text = (f"# Written by Calendar (plugins/calendar/lib/sources.py) from Contacts' accounts and {CALENDARS}: edit "
            f"those instead.\n[general]\nstatus_path = {json.dumps(str(STATUS_DIR))}\n")
    # A Google account not signed in has no token file: left out, or vdirsyncer would open a browser to sign in
    caldav = [s for s in found if s["kind"] == "caldav" and not (s.get("google") and not google_token(s["name"]).exists())]
    text += "".join(pair(s) for s in caldav)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = VDIRSYNCER_CONFIG.with_suffix(".tmp")
    tmp.write_text(text)
    tmp.replace(VDIRSYNCER_CONFIG)
    # vdirsyncer makes a calendar's folder only after asking (discover); an ICS source's one is ours
    for s in found:
        (DATA_DIR / s["name"] / (FEED if s["kind"] == "ics" else "")).mkdir(parents=True, exist_ok=True)
    return caldav


def any_source():
    """0 if there is something to sync, 1 if not: the timer then skips its round instead of failing every 15 minutes
    (#2527). A broken calendars.conf is 0 too, so the sync runs and reports it where it is seen (the unit's failure)."""
    try:
        return 0 if sources() else 1
    except SystemExit:
        return 0


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "names"
    if what == "any":
        sys.exit(any_source())
    if what == "write":
        found = write()
    elif what in ("names", "list"):
        kind = sys.argv[2] if len(sys.argv) > 2 else None
        found = [s for s in sources() if kind in (None, s["kind"]) or (kind == "google" and s.get("google"))]
    else:
        sys.exit(__doc__)
    if what == "list":
        print(json.dumps([{"name": s["name"], "kind": s["kind"], "read_only": s["read_only"]} for s in found]))
    else:
        for s in found:
            print(s["name"])
