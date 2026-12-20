#!/usr/bin/env python3
"""Claude adds and changes contacts (#5544): `contacts add`, `contacts update`, their undo `contacts restore`, and
`contacts shared`, the tools' asks_if (mcp.json's contacts_add and contacts_update).

    claude_edit.py add [--json]            the new contact on stdin as JSON (below); prints the card and its undo
    claude_edit.py update [--json] ID      the changes on stdin as JSON; ID is a person's id (contacts find)
    claude_edit.py restore [--json] UNDO   the cards back as they were before the add or update that printed UNDO
    claude_edit.py shared [--account A] [--who ID]
                                           yes when the card goes in, or is in, an account others see (accounts.conf's
                                           `shared = yes`), so Claude's card asks every time; no otherwise

add takes {given, family, company, title, nickname, birthday, note, emails, phones, urls, addresses, account,
duplicate}: emails, phones and urls are [{value, label}], addresses [{street, code, city, region, country, label}].
account is where it goes (the first of accounts.conf without it); someone of the same name there already is refused
unless duplicate is true, as one person on two cards is what Claude's add would make most often.
update takes {given, family, company, title, nickname, birthday, note_append, add_emails, add_phones, add_urls,
add_addresses, remove_emails, remove_phones, remove_urls, remove_addresses, account}: a field given replaces the
card's ("" clears it), lines are added or removed by value (a number by its last 9 digits, an address by its words, as
cards.people tells them apart), and the note is only added to: Claude reads it masked, and writing it back whole would
lose what the mask hid. Every card of the person changes (one per account, as people() shows them as one), or the
account's alone.

Both write through edit.save, so a card keeps everything else it has, to the byte, and its base for merge.py. Claude's
calls (NIGHTDRIVE_MCP=1) write only the parts Access gives Claude (lookup.claude_fields): a part it can't read it can't
write either, and changing a card counts the person among the hour's people (given.py). Each write keeps the files as
they were (UNDO_DIR), and restore puts them back only while they are as the write left them (calendar's change.py does
the same): an undo an hour later mustn't write over what the phone changed since. Then `contacts sync` takes the
accounts' change to the server; when it can't, the next round does.
"""

import base64
import configparser
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

import cards
import edit
import given as given_lib
import lookup
import signal_emit

HOME = Path.home()
UNDO_DIR = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "contacts/undo"
KEEP_UNDO = 50          # the undos kept: Claude's changes log keeps 100 of every area's, an hour's notification fewer
CONTACTS = Path(__file__).resolve().parent.parent / "bin/contacts"
SYNC_TIMEOUT = 90       # seconds: an account's sync is a few; a server that doesn't answer leaves it to the timer

SCALARS = ("given", "family", "company", "title", "nickname", "birthday")
LINES = ("emails", "phones", "urls", "addresses")
ADDRESS_PARTS = ("street", "code", "city", "region", "country")
DEFAULT_LABEL = {"phones": "mobile"}
# The Access choice (lookup.FIELDS) each part is written under; name and nickname are no choice, as Claude has them always
CHOICE = {"company": "company", "title": "title", "birthday": "birthday", "note": "note", "note_append": "note",
          **{f"{how}{k}": k for k in LINES for how in ("", "add_", "remove_")}}
WORDS = {"company": "companies", "title": "job titles", "emails": "email addresses", "phones": "phone numbers",
         "addresses": "street addresses", "birthday": "birthdays", "urls": "web addresses", "note": "notes"}


def fail(message):
    sys.exit(message)


def guard(data):
    """Refuses a part Access doesn't give Claude, before anything is written"""
    for key, value in data.items():
        choice = CHOICE.get(key)
        # Present at all: "" would clear a part Claude can't see, as much a write as a new value
        if choice and value not in (None, []) and not lookup.shown(choice):
            fail(f"The user's Access (Settings › Claude › Access › Contacts) doesn't give Claude {WORDS[choice]}, so it "
                 "can't write them either. Ask the user to add it in Contacts.")


def text_of(value):
    return value.strip() if isinstance(value, str) else ""


def new_lines(kind, items):
    """Claude's lines as edit.save takes new ones (ref -1, no orig): a string alone is a value"""
    out = []
    for x in items or []:
        x = {"value": x} if isinstance(x, str) else x if isinstance(x, dict) else {}
        line = {"label": text_of(x.get("label")) or DEFAULT_LABEL.get(kind, ""), "ref": -1, "orig": None}
        if kind == "addresses":
            line.update({k: text_of(x.get(k)) for k in ADDRESS_PARTS})
            if not any(line[k] for k in ADDRESS_PARTS):
                continue
        else:
            line["value"] = text_of(x.get("value")).replace("\n", " ")
            if not line["value"]:
                continue
        out.append(line)
    return out


def key_of(kind, v):
    """A line as people() tells one from another: an email in any case, a number by its last 9 digits, an address by
    its words"""
    if kind == "emails":
        return v["value"].strip().lower()
    if kind == "phones":
        return re.sub(r"\D", "", v["value"])[-9:]
    if kind == "addresses":
        return cards.address_key(v if "lines" in v else {"lines": [v.get(k, "") for k in ADDRESS_PARTS]})
    return v["value"].strip()


def removed_key(kind, value):
    """A value to remove as Claude gives it (an address as contacts_card shows it, its lines) as key_of's"""
    value = text_of(value)
    return key_of(kind, {"lines": value.split("\n")} if kind == "addresses" else {"value": value})


def check_birthday(text):
    """edit.birthday's check, before a write: a bad date stops the call, not a save halfway"""
    if text_of(text):
        edit.birthday(text, False)


def shared(account):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(cards.ACCOUNTS)
    return parser.getboolean("account " + account, "shared", fallback=False)


def account_names():
    return dict(cards.accounts())


def pick_account(account):
    names = account_names()
    if not names:
        fail("Contacts has no accounts yet: the user sets one up in Contacts (contacts setup).")
    account = text_of(account)
    if not account:
        return next(iter(names))
    found = next((a for a, n in names.items() if account in (a, n) or account.lower() == n.lower()), None)
    if not found:
        fail(f"No such account in Contacts: {account}. Its accounts: " + ", ".join(f"{n} ({a})" for a, n in names.items()))
    return found


def draft_of(x):
    """A card as the editor's draft (ContactEditor.fromCard), with itself as loaded: what isn't changed stays"""
    def line(v):
        return dict(v, orig=dict(v))
    draft = {"id": x["id"], "account": x["account"], "given": x["given"], "family": x["family"],
             "company": x["company"], "title": x["title"], "nickname": x["nickname"], "note": x["note"],
             "birthday": x["birthday"], "newPhoto": None, **{k: [line(v) for v in x[k]] for k in LINES}}
    draft["loaded"] = json.loads(json.dumps(draft))
    return draft


def changed_draft(x, data):
    """The draft of card x with update's changes: (draft, whether anything changed)"""
    d = draft_of(x)
    for k in SCALARS:
        if isinstance(data.get(k), str):
            d[k] = data[k].strip()
    if d["birthday"] and d["birthday"] != d["loaded"]["birthday"]:
        d["birthday"] = edit.birthday(d["birthday"], False)[2]     # 3.5.1980 as the card shows it: 1980-05-03
    extra = text_of(data.get("note_append"))
    if extra:
        d["note"] = (d["note"] + "\n\n" + extra).strip() if d["note"] else extra
    for kind in LINES:
        gone = {removed_key(kind, v) for v in data.get("remove_" + kind) or []} - {""}
        d[kind] = [v for v in d[kind] if key_of(kind, v) not in gone]
        have = {key_of(kind, v) for v in d[kind]}
        for v in new_lines(kind, data.get("add_" + kind)):
            if key_of(kind, v) not in have:      # already on the card: added once, not twice
                have.add(key_of(kind, v))
                d[kind].append(v)
    loaded = d["loaded"]
    same = all(d[k] == loaded[k] for k in SCALARS + ("note",)) and all(
        [key_of(kind, v) for v in d[kind]] == [key_of(kind, v) for v in loaded[kind]] for kind in LINES)
    return d, not same


def snapshot(files):
    """files: [(card id, bytes before or None, bytes after or None)] to UNDO_DIR; the id restore() takes"""
    UNDO_DIR.mkdir(parents=True, exist_ok=True)
    sid = f"{time.time_ns():x}"
    keep = lambda b: None if b is None else base64.b64encode(b).decode()   # noqa: E731
    data = {"files": [{"id": cid, "before": keep(before), "after": keep(after)} for cid, before, after in files]}
    tmp = UNDO_DIR / f"{sid}.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(UNDO_DIR / f"{sid}.json")
    for old in sorted(UNDO_DIR.glob("*.json"))[:-KEEP_UNDO]:
        old.unlink(missing_ok=True)
    return sid


def read(cid):
    path = edit.card_path(cid)
    return path.read_bytes() if path.is_file() else None


def sync(accounts, force=()):
    """`contacts sync` for these accounts (--force-delete for those an undo emptied, as the window's delete does);
    False when it couldn't, and the next round takes the change"""
    ok = True
    for group, flag in ((sorted(set(accounts) - set(force)), []), (sorted(set(force)), ["--force-delete"])):
        if not group:
            continue
        try:
            ok = subprocess.run([str(CONTACTS), "sync", *flag, *group], stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=SYNC_TIMEOUT).returncode == 0 and ok
        except (OSError, subprocess.TimeoutExpired):
            ok = False
    return ok


def written(cid, sid, synced):
    """The person the card is now, as contacts_card gives them (only what Access gives Claude), with the undo"""
    people = cards.people(cards.load(photos=False)[1])
    p = next((x for x in people if cid in x["ids"]), None)
    out = dict(lookup.whole(p)) if p else {"id": cid}
    names = account_names()
    out.update({"undo": sid, "account_name": names.get(cid.split("/")[0], cid.split("/")[0]), "synced": synced})
    if not synced:
        out["note_sync"] = "Saved on this computer; the next sync takes it to the server."
    return out


def add(data):
    guard(data)
    check_birthday(data.get("birthday"))
    account = pick_account(data.get("account"))
    draft = {"id": "", "account": account, "newPhoto": None,
             **{k: text_of(data.get(k)) for k in SCALARS + ("note",)},
             **{k: new_lines(k, data.get(k)) for k in LINES}}
    name = " ".join(x for x in (draft["given"], draft["family"]) if x) or draft["company"]
    if name and data.get("duplicate") is not True:
        same = next((x for x in cards.load(photos=False)[1]
                     if x["account"] == account and x["name"].casefold() == name.casefold()), None)
        if same:
            fail(f"{name} is in {account_names().get(account, account)} already (id {same['id']}): change that card "
                 "with contacts_update, or add with duplicate true if this is another person of the same name.")
    # Counted before it is written: the reply is the person as cards.people() makes them, which may join a card of
    # theirs in another account, and over the hour's limit nothing must be left written without its undo
    uid = str(uuid.uuid4()).upper()
    cid = str((edit.collection(account) / (uid + ".vcf")).relative_to(edit.DATA_DIR))
    if lookup.SHOWN is not None:
        given_lib.take([cid])
    path = edit.save(draft, uid=uid)
    sid = snapshot([(cid, None, path.read_bytes())])
    return written(cid, sid, sync([account]))


def update(who, data):
    guard(data)
    check_birthday(data.get("birthday"))
    contacts = cards.load(photos=False)[1]
    p = next((x for x in cards.people(contacts) if who.strip() in x["ids"]), None)
    if p is None:
        fail(f"Not in your contacts: {who}. Find them by name first (contacts_find) for their id.")
    account = pick_account(data["account"]) if text_of(data.get("account")) else None
    ids = [i for i in p["ids"] if account is None or i.split("/")[0] == account]
    if not ids:
        fail(f"{p['name']} has no card in {account_names().get(account, account)}: their accounts are "
             + ", ".join(account_names().get(a, a) for a in p["accounts"]) + ".")
    if lookup.SHOWN is not None:
        given_lib.take([p["id"]])
    by_id = {x["id"]: x for x in contacts}
    plans = [changed_draft(by_id[i], data) for i in ids]
    if lookup.SHOWN is not None and any(not (d["given"] or d["family"] or (d["company"] and lookup.shown("company")))
                                        for d, _ in plans):
        # edit.save would name the card by its company, email or number, which Access may hide from Claude
        fail("A contact needs a name: give the new first or last name rather than clearing both.")
    if not any(c for _, c in plans):
        fail(f"Nothing to change: {p['name']}'s card has all that already.")
    done = []
    try:
        for d, changed in plans:
            if changed:
                before = read(d["id"])
                edit.save(d)
                after = read(d["id"])
                if after != before:         # edit.save leaves a card the change didn't change as it was
                    done.append((d["id"], before, after))
    except BaseException:
        # One card written and the next refused: the written ones go back, so the person isn't half changed
        for cid, before, _ in done:
            if before is not None:
                put(cid, before)
        raise
    if not done:
        fail(f"Nothing to change: {p['name']}'s card has all that already.")
    sid = snapshot(done)
    return written(done[0][0], sid, sync({cid.split("/")[0] for cid, _, _ in done}))


def put(cid, content):
    path = edit.card_path(cid)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def restore(sid):
    snap = UNDO_DIR / f"{sid}.json"
    if not re.fullmatch(r"[0-9a-f]+", sid or "") or not snap.is_file():
        fail(f"Nothing to undo with {sid!r}: it is undone already, or too old.")
    read64 = lambda b: None if b is None else base64.b64decode(b)   # noqa: E731
    files = [(f["id"], read64(f["before"]), read64(f["after"])) for f in json.loads(snap.read_text())["files"]]
    # Every card checked before any is touched: one changed since leaves the whole change as it is
    for cid, _, after in files:
        if read(cid) != after:
            fail("The contact has changed since, so the undo would lose that: nothing was changed. Change it back by "
                 "hand if need be.")
    emptied = []
    for cid, before, after in files:
        if before is None:
            emptied += edit.delete([cid])
        else:
            account = cid.split("/")[0]
            uid = next((x["uid"] for x in cards.load(photos=False)[1] if x["id"] == cid), "")
            edit.keep_base(account, uid, after.decode(errors="replace"))
            put(cid, before)
            signal_emit.card("contact.changed", cid, before.decode(errors="replace"), "user")
    snap.unlink()
    synced = sync({cid.split("/")[0] for cid, _, _ in files}, force=emptied)
    return {"restored": sid, "synced": synced}


def is_shared(argv):
    """asks_if: the account add would write to, or the person's accounts (all, or --account's) update would"""
    opts = dict(zip(argv[::2], argv[1::2]))
    account = text_of(opts.get("--account"))
    who = text_of(opts.get("--who"))
    if who:
        p = next((x for x in cards.people(cards.load(photos=False)[1]) if who in x["ids"]), None)
        if p is None:
            fail(f"Not in your contacts: {who}. Find them by name first (contacts_find) for their id.")
        accounts = [pick_account(account)] if account else p["accounts"]
    else:
        accounts = [pick_account(account)]
    return "yes" if any(shared(a) for a in accounts) else "no"


def stdin_json():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        fail("The contact comes as JSON on stdin.")
    if not isinstance(data, dict):
        fail("The contact comes as a JSON object on stdin.")
    return data


def run(args):
    if args[:1] == ["add"] and len(args) == 1:
        return add(stdin_json())
    if args[:1] == ["update"] and len(args) == 2:
        return update(args[1], stdin_json())
    if args[:1] == ["restore"] and len(args) == 2:
        return restore(args[1])
    sys.exit(__doc__)


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if args[:1] == ["shared"]:
        print(is_shared(args[1:]))
        return
    try:
        result = run(args)
    except LookupError as e:        # given.py's hour's limit, counted before anything is written
        fail(str(e))
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    elif "restored" in result:
        print("Put back as it was." + ("" if result["synced"] else " The next sync takes it to the server."))
    else:
        print(lookup.text_card(result) + f"\n  (undo: contacts restore {result['undo']})")


if __name__ == "__main__":
    main(sys.argv[1:])
