"""The demo's Tasks view (taskview.py): a few made-up tasks in a folder of its own, changed there only, the computer's
Tasks untouched. Its changes are written to the files directly, as the iOS app writes its copy (no `tasks` command,
no numbers: a task added here stays "new", as one added on the phone does until a computer numbers it).
"""
import tempfile
import uuid
from datetime import date, datetime, timedelta

import taskview
import note_edit     # Tasks' library, whose path taskview adds
from taskview import Files, attach, due_fields, ics, kind, picture, steps, store, text, uid_of

LISTS = {"nightdrive": "Nightdrive", "home": "Home"}
# Their look in the sidebar (taskview.look): icon, colour, pinned
LOOKS = {"nightdrive": ("rocket", "#c071eb", "1"), "home": ("house", "#9ece6a", "")}


def session(n):
    """A demo task's Claude session: its id, which tasklive.Demo gives a state"""
    return f"X-NIGHTDRIVE-SESSION:demo-session-{n}"


def sample(today):
    """(list, number, title, due, extra props) of the demo's tasks, dated from today"""
    d = lambda n: (today + timedelta(days=n)).strftime("%Y%m%d")
    # Needs you's reasons (Status.js): a reply not read (4101), a turn working (4102), a plan accepted (4103), a branch
    # to land (4104), a permission asked (4105), Ready (4111, with a step of the user's own), a plan ready (4107), and one
    # a terminal's session said waits for you (4108). Not one of them due ahead: that waits out of Needs you (#4487)
    return [
        ("nightdrive", 4101, "Release notes for 0.7", f"DUE;VALUE=DATE:{d(0)}", ["CATEGORIES:feature", session(4101)]),
        ("nightdrive", 4102, "Mail: threads lose their order after a sync", f"DUE:{d(0)}T140000",
         ["CATEGORIES:bug", session(4102)]),
        ("nightdrive", 4103, "Companion: Tasks in the app", f"DUE;VALUE=DATE:{d(-1)}",
         ["UID:demo-effort", "X-NIGHTDRIVE-PLAN-ACCEPTED:20261201T090000Z",
          "DESCRIPTION:The page's Tasks view answered by the app from its own copy\\, synced through the Hub.\\n\\n"
          "## Plan\\n\\n- [x] The copy's merge (#4104)\\n- [ ] The view on the page (#4105)\\n"
          "- [ ] Docs: `docs/companion.md`"]),
        ("nightdrive", 4104, "The Hub's merge cases", "", ["RELATED-TO;RELTYPE=PARENT:demo-effort", session(4104),
                                                           "X-NIGHTDRIVE-READY:20261201T093000Z"]),
        ("nightdrive", 4105, "Tasks view on the page", "", ["RELATED-TO;RELTYPE=PARENT:demo-effort", session(4105)]),
        ("nightdrive", 4111, "Docs: the Tasks view in Companion", f"DUE;VALUE=DATE:{d(0)}",
         ["CATEGORIES:feature", session(4111), "X-NIGHTDRIVE-READY:20261201T101500Z",
          'X-NIGHTDRIVE-STEPS:[{"text": "Rebuild the website"\\, "cmd": "tools/build.sh"\\, "done": ""}]']),
        ("nightdrive", 4106, "Swift port of merge.py", "", ["RELATED-TO;RELTYPE=PARENT:demo-effort",
                                                           "STATUS:COMPLETED", "COMPLETED:" + d(0) + "T080000Z"]),
        ("nightdrive", 4107, "Idea: a widget for Today", "",
         ["CATEGORIES:idea", "X-NIGHTDRIVE-PLAN:20261202T081000Z"]),
        # A bug and an idea with no session: their rows show the type's glyph where a ring was (#4236)
        ("nightdrive", 4112, "Deck: the queue skips a song after a seek", f"DUE;VALUE=DATE:{d(0)}", ["CATEGORIES:bug"]),
        ("nightdrive", 4113, "Idea: Tasks on the watch", f"DUE;VALUE=DATE:{d(0)}", ["CATEGORIES:idea"]),
        ("home", 4108, "Book the car's service", f"DUE;VALUE=DATE:{d(0)}",
         ["DESCRIPTION:Winter tyres too\\, before the snow.",
          "X-NIGHTDRIVE-WAITING:Which garage: the one in town or by the highway?",
          "X-NIGHTDRIVE-WAITING-AT:20261201T080000Z"]),
        ("home", 4109, "Pay the electricity bill", f"DUE;VALUE=DATE:{d(3)}", []),
        ("home", None, "Buy coffee", f"DUE;VALUE=DATE:{d(0)}", []),
        ("home", 4110, "Return the library books", f"DUE;VALUE=DATE:{d(9)}", []),
        # A task with tasks inside it and no session: its ring is in segments, two of four green (#4279)
        ("home", 4114, "Get the house ready for winter", f"DUE;VALUE=DATE:{d(0)}", ["UID:demo-winter"]),
        ("home", 4115, "Clean the gutters", "", ["RELATED-TO;RELTYPE=PARENT:demo-winter",
                                                  "STATUS:COMPLETED", "COMPLETED:" + d(-1) + "T150000Z"]),
        ("home", 4116, "Drain the garden hose", "", ["RELATED-TO;RELTYPE=PARENT:demo-winter",
                                                      "STATUS:COMPLETED", "COMPLETED:" + d(0) + "T090000Z"]),
        ("home", 4117, "Change to winter tyres", "", ["RELATED-TO;RELTYPE=PARENT:demo-winter"]),
        ("home", 4118, "Bring the patio chairs in", "", ["RELATED-TO;RELTYPE=PARENT:demo-winter"]),
    ]


class Demo(Files):
    def __init__(self, today=None):
        self.dir = tempfile.TemporaryDirectory(prefix="companion-demo-tasks-")
        super().__init__(self.dir.name)
        today = today or date.today()
        for lid, name in LISTS.items():
            (self.root / lid).mkdir()
            (self.root / lid / "displayname").write_text(name + "\n")
            for f, v in zip(("icon", "color", "pinned"), LOOKS.get(lid, ())):
                if v:
                    (self.root / lid / f).write_text(v + "\n")
        for i, (lid, n, title, due, extra) in enumerate(sample(today)):
            uid = next((e[4:] for e in extra if e.startswith("UID:")), f"demo-{i}")
            lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{ics.PRODID}", "BEGIN:VTODO", f"UID:{uid}",
                     "DTSTAMP:20261201T080000Z", f"CREATED:20261201T08{i:02d}00Z", f"SUMMARY:{title}"]
            lines += [due] if due else []
            lines += [f"X-NIGHTDRIVE-NUMBER:{n}"] if n else []
            lines += [e for e in extra if not e.startswith("UID:")]
            if not any(e.startswith("STATUS:") for e in extra):
                lines.append("STATUS:NEEDS-ACTION")
            lines += ["END:VTODO", "END:VCALENDAR"]
            store.write(self.root / lid / f"{uid}.ics", "\r\n".join(lines) + "\r\n")

        self.befores = {}       # an edit's undo: the files as they were before it
        self.landed = set()     # the numbers of the tasks landed here (tasklive.Demo)

    def path(self, uid):
        for f in self.root.glob("*/*.ics"):
            if ics.Task(f.read_text(encoding="utf-8")).get("UID") == uid:
                return f
        raise ValueError("No such task")

    def one(self, uid):
        got = next((t for t in self.read()["tasks"] if t["uid"] == uid), None)
        if not got:
            raise ValueError("No such task")
        return got

    def add(self, body):
        title = text(body, "title", taskview.TITLE_MAX, need=True)
        up = uid_of(body, "parent", need=False)
        lid = self.path(up).parent.name if up else str(body.get("list") or "")
        if not (self.root / lid).is_dir():
            raise ValueError("No such list")
        task = ics.Task.new(title)
        kind.set_kind(task, body.get("kind") or "")
        if body.get("due"):
            set_due(task, body["due"])
        if up:
            task.put(ics.Line("RELATED-TO", {"RELTYPE": "PARENT"}, up))
        task.set("UID", str(uuid.uuid4()))
        store.write(self.root / lid / f"{task.get('UID')}.ics", str(task))
        return {"task": self.one(task.get("UID"))}

    def edit(self, body):
        uid = uid_of(body)
        f = self.path(uid)
        before, undo = {p: p.read_text(encoding="utf-8") for p in self.root.glob("*/*.ics")}, f"u{len(self.befores)}{uid}"
        task = ics.Task(f.read_text(encoding="utf-8"))
        note = text(body, "note", taskview.NOTE_MAX)
        if note is not None and (base := text(body, "note_base", taskview.NOTE_MAX)) is not None:
            now = task.get("DESCRIPTION")
            note, clash = note_edit.merge(base, note, now)
            if clash:
                raise taskview.Conflict(note_edit.plain(now), note)
        if "title" in body:
            task.set("SUMMARY", text(body, "title", taskview.TITLE_MAX, need=True))
        if "note" in body:
            task.set("DESCRIPTION", note or "")
        if "due" in body:
            set_due(task, body["due"])
        if "done" in body and bool(body["done"]) != store.is_done(task):
            close(task) if body["done"] else store.reopen(task)
            if body["done"]:
                self.close_inside(uid)
        task.touch()
        store.write(f, str(task))
        self.befores[undo] = before
        return {"task": self.one(uid), "undo": [undo]}

    def step(self, body):
        """A step ticked, as the computer's `tasks step`"""
        uid = uid_of(body)
        f = self.path(uid)
        task = ics.Task(f.read_text(encoding="utf-8"))
        steps.tick(task, taskview.step_of(body, steps.of(task)), body["on"])
        task.touch()
        store.write(f, str(task))
        return {"task": self.one(uid), "undo": []}

    def restore(self, undo):
        """An edit's Undo, as `tasks restore`: every file as it was before it"""
        for f, words in self.befores.pop(undo, {}).items():
            store.write(f, words)

    def attach(self, body):
        """The picture into the task's attachments' folder, as the app writes it into its copy (attach.py's names)"""
        uid = uid_of(body)
        name, data = picture(body)
        d = attach.folder(self.path(uid))
        d.mkdir(exist_ok=True)
        name = attach.free_name(d, name)
        (d / name).write_bytes(data)
        return {"task": self.one(uid), "name": name}

    def numbered(self, n):
        """The file of the task numbered n, None when there is none"""
        for f in self.root.glob("*/*.ics"):
            if ics.Task(f.read_text(encoding="utf-8")).get("X-NIGHTDRIVE-NUMBER") == str(n):
                return f
        return None

    def start(self, n):
        """An added card's Do task (taskruns.Demo, #4484): the task gets a session, as `tasks start` gives it"""
        f = self.numbered(n)
        if not f:
            raise ValueError("No such task")
        task = ics.Task(f.read_text(encoding="utf-8"))
        task.set("X-NIGHTDRIVE-SESSION", f"demo-session-{n}")
        task.touch()
        store.write(f, str(task))

    def act(self, n, what):
        """The page's Land, Accept plan and Later (taskruns.Demo): their new state, which its buttons wait for (#6199)"""
        f = self.numbered(n)
        if what == "land":
            self.landed.add(int(n))
        elif f:
            task = ics.Task(f.read_text(encoding="utf-8"))
            if what == "accept":
                task.remove("X-NIGHTDRIVE-PLAN")
            else:
                task.set_time("DUE", (datetime.now() + timedelta(hours=1)).replace(second=0, microsecond=0))
            task.touch()
            store.write(f, str(task))

    def forget(self, n):
        """An added card's Undo: the task gone, as `tasks restore` takes an added one away"""
        f = self.numbered(n)
        if f:
            f.unlink()

    def close_inside(self, uid):
        """Done with the tasks inside it, as the page asked (the computer's `tasks done --with-inner`)"""
        for f in self.root.glob("*/*.ics"):
            t = ics.Task(f.read_text(encoding="utf-8"))
            if taskview.parent(t) == uid and not store.is_done(t):
                close(t)
                t.touch()
                store.write(f, str(t))
                self.close_inside(t.get("UID"))


def set_due(task, due):
    f = due_fields(due)
    if not f["day"]:
        task.remove("DUE")
        return
    day = datetime.strptime(f["day"], "%Y-%m-%d")
    task.set_time("DUE", day.replace(hour=int(f["time"][:2]), minute=int(f["time"][3:])) if f["time"] else day.date())


def close(task):
    task.set("STATUS", "COMPLETED")
    task.put(ics.Line("COMPLETED", {}, ics.stamp()))
    task.put(ics.Line("PERCENT-COMPLETE", {}, "100"))
