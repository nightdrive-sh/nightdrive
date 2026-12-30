"""The page's Tasks view (web/tasks.js, #3401) from this computer: GET /api/tasks and POST /api/tasks/add|edit|attach|step
(protocol.md › The Tasks view).

Nightdrive's iOS app answers the same requests itself (step excepted: it passes that on to here, #6032), from its own copy of the tasks that it syncs through
the Hub (nightdrive-companion's TasksCopy.swift), so the view works with the computer off. In a browser the page came
from the computer, and this answers them from Tasks' own files. The JSON is the same both ways: a change to it is a
change to both.

Reading is Tasks' library on the files (plugins/tasks/lib), with a parse kept per file until it changes, so the view's
look every few seconds costs a stat of each file. Every change goes through the `tasks` command, as the window's
does: its numbers, undo and signals are Tasks'.
"""
import base64
import binascii
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta
from pathlib import Path

import taskruns

# Tasks' library, from the repo this file is in (config/companion/lib -> plugins/tasks/lib), as the Hub's rule does
TASKS_LIB = Path(__file__).resolve().parents[3] / "plugins/tasks/lib"
if str(TASKS_LIB) not in sys.path:
    sys.path.insert(0, str(TASKS_LIB))
import attach  # noqa: E402
import ics  # noqa: E402
import kind  # noqa: E402
import numbering  # noqa: E402
import order  # noqa: E402
import plan  # noqa: E402
import steps  # noqa: E402
import store  # noqa: E402
import track  # noqa: E402
import waits_for  # noqa: E402

SESSION = "X-NIGHTDRIVE-SESSION"    # work.SESSION: work.py itself reads Claude's files, which this doesn't need
# A list's look and place, files in its folder beside displayname that the Hub syncs with it (look.py, pin.py, archive.py)
LOOK_FILES = ("icon", "color", "pinned", "place", "archived")

DONE_DAYS = 2           # a task done within this many days is still sent: ticked on the phone, it stays to be undone
UID = re.compile(r"[A-Za-z0-9@._:-]{1,200}")
DUE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2}))?")
TITLE_MAX = 500
NOTE_MAX = 100_000
# A picture added with a new task (#4416): the page sends a photo scaled down (2560 px, JPEG) or a screenshot as it is,
# so a few MB; the bound keeps a body the server reads whole in memory small (server.py's ATTACH_BODY, base64's 4/3)
PICTURE_MAX = 8 * 1024 * 1024


class Conflict(Exception):
    """The note's lines the page changed were changed elsewhere too since it read them (#4778): nothing was written.
    note: it as it is now; merged: both versions in it, for the page's editor to go on from, as the window's does"""

    def __init__(self, note, merged):
        super().__init__("The note changed meanwhile, in the same lines: it wasn't written over.")
        self.note, self.merged = note, merged


def priority(task):
    """high, low or "" (normal), as Tasks' rows have it"""
    p = task.get("PRIORITY", "0")
    n = int(p) if p.isdigit() else 0
    return "high" if 1 <= n <= 4 else "low" if n >= 6 else ""


def parent(task):
    line = task.line("RELATED-TO")
    if line is None or line.params.get("RELTYPE", "PARENT").upper() != "PARENT":
        return None
    return line.value.strip() or None


def task_json(list_id, task):
    """One task as the view reads it (protocol.md › The Tasks view)"""
    return {"uid": task.get("UID"), "list": list_id, "title": task.get("SUMMARY"), "note": task.get("DESCRIPTION"),
            "due": ics.as_text(task.time("DUE")), "done": store.is_done(task),
            "completed": ics.as_text(task.time("COMPLETED")), "kind": kind.of(task),
            "number": numbering.number(task), "parent": parent(task), "priority": priority(task),
            "order": order.key(task), "rank": order.rank(task),     # before the order in a due group (#4871)
            "created": ics.as_text(task.time("CREATED")), **needs(task)}


def needs(task):
    """What Needs you reads in the task's own file (Status.js, as cli.py's row has it), so the app's copy has it too:
    its session's id, why it waits and since when, when Claude said it is ready or its plan is, the plan accepted, and
    the steps of the user's own its Done asks about (#4205), the tasks it waits for before Ready (#4369: all it names,
    the page keeps the open ones). A done task waits for nothing"""
    done = store.is_done(task)
    return {"session": task.get(SESSION).strip(), "waiting": "" if done else track.waiting(task),
            "waiting_at": "" if done else track.waiting_at(task), "waiting_by": track.waiting_by(task),
            "ready_at": "" if done else track.ready(task), "plan_at": "" if done else plan.ready(task),
            "accepted": bool(plan.accepted(task)), "steps": steps.of(task),
            "waits_for": [] if done else waits_for.of(task)}


def look(folder):
    """A list's icon, colour, place among the pinned or the rest and whether it is archived, from its folder's files: as Tasks'
    sidebar has them (look.py, pin.py, archive.py), checked as loosely as the page needs (it only draws them)"""
    def read(name):
        try:
            return (folder / name).read_text(encoding="utf-8").strip()[:40]
        except (OSError, UnicodeDecodeError):
            return ""
    icon, color, pinned, place = read("icon"), read("color")[:7], read("pinned"), read("place")
    return {"icon": icon if re.fullmatch(r"[a-z0-9-]+", icon) else "",
            "color": color.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "",
            "pinned": int(pinned) if pinned.isdigit() else 0, "place": int(place) if place.isdigit() else 0,
            "archived": (folder / "archived").is_file()}


def unsettled(tasks):
    """The done tasks with an open one inside at any depth (#4403), as the desktop's Status.unsettled: their parent's
    count has them open, as Done's question names the open one"""
    by = {t["uid"]: t for t in tasks}
    out = set()
    for t in tasks:
        if not t["done"]:
            up = by.get(t["parent"])
            for _ in range(20):     # inner_done.DEPTH: a loop mustn't hang it
                if up is None:
                    break
                if up["done"]:
                    out.add(up["uid"])
                up = by.get(up["parent"])
    return out


def shown(tasks, now):
    """The tasks the view gets: the open ones and those done since DONE_DAYS ago, each with its inner tasks' count
    (open and done, of all of them: a project's row reads 2/5)"""
    since = ics.as_text(now - timedelta(days=DONE_DAYS))
    loose = unsettled(tasks)
    inner = {}
    for t in tasks:
        if t["parent"]:
            c = inner.setdefault(t["parent"], {"open": 0, "done": 0})
            c["done" if t["done"] and t["uid"] not in loose else "open"] += 1
    out = []
    for t in tasks:
        if t["done"] and not (t["completed"] and t["completed"] >= since):
            continue
        out.append(dict(t, inner=inner.get(t["uid"], {"open": 0, "done": 0})))
    return out


DONE_OF_MAX = 200       # numbers asked at once (web/taskrefdone.js MOST)


class Files:
    """Tasks' files, read when they change"""

    def __init__(self, root=None):
        self.root = Path(root) if root else store.DATA
        self.parsed = {}        # path: ((mtime_ns, size), task json or None)
        # GET /api/tasks and /api/tasks/live read at once on the server's threads: both deleting a gone file's key
        # raised KeyError in one, and the server dropped its request (#4779)
        self.lock = threading.Lock()

    def scan(self):
        """[(list id, path, stat)] and the lists' names, by a stat of each file"""
        files, lists = [], []
        if not self.root.is_dir():
            return files, lists
        for d in sorted(self.root.iterdir()):
            if not d.is_dir() or d.name.startswith(".") or store.is_quick(d):    # quick tasks: no list (#4488)
                continue
            named = d / "displayname"
            try:
                name = named.read_text(encoding="utf-8").strip() if named.is_file() else ""
            except OSError:
                name = ""
            lists.append({"id": d.name, "name": name or d.name, **look(d)})
            for f in d.iterdir():
                if f.suffix == ".ics" and not f.name.startswith("."):
                    try:
                        st = f.stat()
                    except OSError:
                        continue
                    files.append((d.name, f, (st.st_mtime_ns, st.st_size)))
        lists.sort(key=lambda l: l["name"].lower())
        return files, lists

    def read(self, since=None, now=None):
        files, lists = self.scan()
        sig = hashlib.sha256(json.dumps([[str(f), s] for _, f, s in sorted(files, key=lambda x: str(x[1]))] +
                                        [sorted(l.items()) for l in lists]).encode()).hexdigest()[:16]
        if since and since == sig:
            return {"version": sig, "same": True}
        with self.lock:
            tasks, seen = [], set()
            for list_id, f, stat in files:
                key = str(f)
                seen.add(key)
                old = self.parsed.get(key)
                if not old or old[0] != stat:
                    try:
                        old = (stat, task_json(list_id, ics.Task(f.read_text(encoding="utf-8", errors="replace"))))
                    except (OSError, ValueError):
                        old = (stat, None)
                    self.parsed[key] = old
                if old[1]:
                    tasks.append(old[1])
            for gone in set(self.parsed) - seen:
                del self.parsed[gone]
        now = now or datetime.now()
        return {"version": sig, "today": now.date().isoformat(), "lists": lists, "tasks": shown(tasks, now),
                "source": "computer"}

    def row(self, number):
        """Task number as the view reads it, done long ago too (a #N in a conversation, #6058), None when there is none"""
        self.read()
        with self.lock:
            tasks = [t for _, t in self.parsed.values() if t]
        mine = next((t for t in tasks if t["number"] and int(t["number"]) == number), None)
        if not mine:
            return None
        inside = [t["done"] for t in tasks if t["parent"] == mine["uid"]]
        return dict(mine, inner={"open": inside.count(False), "done": inside.count(True)})

    def done_of(self, numbers):
        """{number: whether it is done} of those a task has, however long ago it was done (a #N's check, #6369)"""
        want = {n for n in numbers[:DONE_OF_MAX] if n.isascii() and n.isdigit()}
        self.read()
        with self.lock:
            tasks = [t for _, t in self.parsed.values() if t]
        return {str(t["number"]): bool(t["done"]) for t in tasks if t["number"] and str(t["number"]) in want}

    def one(self, uid):
        lst, _, task = store.find(uid)
        every = self.read()["tasks"]
        mine = next((t for t in every if t["uid"] == task.get("UID")), None)
        return mine or dict(task_json(lst["id"], task), inner={"open": 0, "done": 0})


# MARK: Changes, through the `tasks` command

def due_fields(due):
    """The page's due ("YYYY-MM-DD", "YYYY-MM-DDTHH:MM", or "" / None for none) as `tasks edit --stdin`'s day and time"""
    if not due:
        return {"day": "", "time": ""}
    m = DUE.fullmatch(str(due))
    if not m:
        raise ValueError("A due is YYYY-MM-DD or YYYY-MM-DDTHH:MM")
    return {"day": m.group(1), "time": m.group(2) or ""}


def text(body, name, most, need=False):
    v = body.get(name)
    if v is None and not need:
        return None
    if not isinstance(v, str) or (need and not v.strip()):
        raise ValueError(f"No {name}")
    if len(v) > most:
        raise ValueError(f"The {name} is too long")
    return v.strip() if name == "title" else v


def uid_of(body, name="uid", need=True):
    v = body.get(name)
    if not v and not need:
        return None
    if not isinstance(v, str) or not UID.fullmatch(v):
        raise ValueError("No such task")
    return v


def step_of(body, every):
    """The step the page ticks, as `tasks step` names it: by its id, else by its place from 0 with its words, or by its
    words alone when another was removed before it. The app's copy leaves the ids out, so its page has only the rest"""
    want = body.get("step")
    if not isinstance(want, dict) or not isinstance(body.get("on"), bool):
        raise ValueError("No such step")
    at = next((i for i, s in enumerate(every) if s.get("id") and s["id"] == want.get("id")), None)
    if at is None and not want.get("id"):
        fits = [i for i, s in enumerate(every) if (s["text"], s["cmd"]) == (want.get("text"), want.get("cmd") or "")]
        # Two of the same words with neither in its place: which one was meant can't be told
        at = want.get("at") if want.get("at") in fits else fits[0] if len(fits) == 1 else None
    if at is None:
        raise ValueError("That step isn't on the task any more")
    return every[at].get("id") or str(at + 1)


def picture(body):
    """The page's picture (#4416): {name, data} with data in base64, as (a name Tasks keeps, its bytes). Pictures
    only (attach.IMAGES), as the page offers no other file and a device's file the window would show as one."""
    name = attach.clean_name(str(body.get("name") or ""))
    if Path(name).suffix.lower() not in attach.IMAGES:
        raise ValueError("Only a picture can be attached here (.png, .jpg, …)")
    raw = body.get("data")
    if not isinstance(raw, str) or not raw:
        raise ValueError("No picture")
    if len(raw) > PICTURE_MAX * 4 // 3 + 4:
        raise ValueError(f"The picture is over {PICTURE_MAX // 1024 // 1024} MB")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The picture isn't base64") from None
    if not data or len(data) > PICTURE_MAX:
        raise ValueError(f"The picture is over {PICTURE_MAX // 1024 // 1024} MB")
    return name, data


def call(args, stdin=None):
    """`tasks ARGS` as the user's (taskruns' environment), its JSON answer"""
    if not taskruns.TASKS:
        raise ValueError("Tasks isn't installed")
    env = dict(os.environ, NIGHTDRIVE_TASKS_BY="user")
    out = subprocess.run([taskruns.TASKS, *args], input=stdin, capture_output=True, text=True, timeout=20, env=env)
    if out.returncode != 0:
        said = (out.stderr or out.stdout).strip().splitlines()
        raise ValueError(said[-1] if said else "Tasks said no")
    return json.loads(out.stdout) if out.stdout.strip() else {}


class Computer(Files):
    """The view's requests on this computer's Tasks"""

    def add(self, body):
        new = {"title": text(body, "title", TITLE_MAX, need=True), "kind": kind.check(body.get("kind") or "")}
        lst = body.get("list")
        if lst:
            new["list"] = str(lst)
        if body.get("due"):
            new.update(due_fields(body["due"]))
        up = uid_of(body, "parent", need=False)
        made = call(["add", "--json", "--stdin"] + ([f"--parent={up}"] if up else []), json.dumps(new))
        return {"task": self.one(made["id"])}

    def edit(self, body):
        uid = uid_of(body)
        change = {"id": uid}
        for name, most in (("title", TITLE_MAX), ("note", NOTE_MAX)):
            v = text(body, name, most, need=name == "title" and "title" in body)
            if v is not None:
                change[name] = v
        if "note" in change and (base := text(body, "note_base", NOTE_MAX)) is not None:
            change["note_base"] = base
        if "due" in body:
            change.update(due_fields(body["due"]))
        undo = []        # the changes' own undos (`tasks restore`), newest first: they put back what else a change took along
        if len(change) > 1:
            got = call(["edit", "--json", "--stdin"], json.dumps(change))
            if got.get("clash"):
                raise Conflict(got["note"], got["merged"])
            undo = [got["undo"]] if got.get("undo") else []
        if "done" in body:
            now = self.one(uid)
            if bool(body["done"]) != now["done"]:
                # The phone's Done is the user's, with the tasks inside it (the page asked first); steps_done: the
                # steps of the user's own it asked about ticked in the same change (#4205)
                ticks = ["--steps-done"] if body.get("steps_done") is True else []
                # anyway: its run's files uncommitted or its waiting, which the page asked about too (#4303)
                ticks += ["--anyway"] if body.get("anyway") is True else []
                got = call(["done", "--json", "--with-inner", *ticks, "--", uid] if body["done"] else ["undone", "--json", "--", uid])
                undo = ([got["undo"]] if got.get("undo") else []) + undo
        return {"task": self.one(uid), "undo": undo}

    def step(self, body):
        """POST /api/tasks/step (#6032): a step of the user's own ticked or opened again by `tasks step`, as the window
        does it. Its command is never run from the page"""
        uid = uid_of(body)
        which = step_of(body, self.one(uid)["steps"])
        got = call(["step", "--json", "--tick" if body["on"] else "--untick", which, "--", uid])
        return {"task": self.one(uid), "undo": [got["undo"]] if got.get("undo") else []}

    def attach(self, body):
        """POST /api/tasks/attach (#4416): `tasks attach`, from a file of the picture's name in a folder of its own, so
        Tasks keeps its name (" 2" before the suffix when the task has one by that name already)"""
        uid = uid_of(body)
        name, data = picture(body)
        with tempfile.TemporaryDirectory(prefix="companion-attach-") as d:
            f = Path(d) / name
            f.write_bytes(data)
            made = call(["attach", "--json", "--", uid, str(f)])
        return {"task": self.one(uid), "name": (made.get("attached") or [name])[0]}
