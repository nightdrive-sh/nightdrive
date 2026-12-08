"""Tasks' rule for the Hub (apps.py): the vdir in ~/.local/share/nightdrive/tasks, a folder per list and an .ics file
per task (plugins/tasks/lib/store.py).

A task edited on two devices is merged field by field from the version both last agreed on (Tasks' merge.py,
#3397): a value that lost goes in the task's notes. When it can't be (no agreed version: a first sync, a new Hub; a
file that isn't a task) both are kept (#3395): the Hub's stays in the task's place, and this computer's becomes a task
of its own beside it, with a UID and a number of its own and the computer's name after its title ("Buy milk
(laptop)"), so both show in the window and the person picks. A task that comes without a number (from Companion) gets
the next free one here, and of two tasks with one number the newer moves (numbering.after_pull, #4072). A task deleted
on another device goes to Tasks' own trash (30 days), as a deletion in the window does.
"""
import os
import shutil
import sys
import uuid
from pathlib import Path

import apps
import nfc

# The Tasks plugin's library, from the repo this file is in (config/hub/lib -> plugins/tasks/lib): the same code that
# writes the files reads them here, so a copy is a task Tasks reads as its own. resolve(): ~/.config/hub is a link.
TASKS_LIB = Path(__file__).resolve().parents[3] / "plugins/tasks/lib"
sys.path.insert(0, str(TASKS_LIB))
import ics  # noqa: E402
import merge as task_merge  # noqa: E402
import numbering  # noqa: E402
import quick  # noqa: E402
import store  # noqa: E402


class TasksRule(apps.Rule):
    name = "tasks"
    # Tasks' own folder, emptied by Tasks when its last list is deleted: only a disk gone from under it is held
    holds_emptied = False

    def root(self):
        return str(store.DATA)

    def watcher(self):
        # The Tasks window's own watch on the vdir (lists, tasks and attachments' folders, one made later too)
        import watch
        return watch.Watcher(self.root())

    def accept(self, path):
        # A list's folder and a file in it (task.ics, displayname, color): what a vdir holds, and a task's attachments
        # in its folder beside it (list/task.files/name, #3894). The quick tasks' folder too, with the marker that keeps
        # it out of the lists (store.is_quick, #4509). Anything else deeper or at the top is no list's, so
        # not Tasks' to send.
        parts = path.split("/")
        if not apps.safe_path(path):
            return False        # "../x", ".hidden": no list's (#4347)
        return len(parts) == 2 or (len(parts) == 3 and parts[1].endswith(".files"))

    def keeps_base(self, path):
        return path.endswith(".ics")

    def merge(self, path, base, mine, theirs):
        if not self.keeps_base(path):
            return None
        m = task_merge.merge(base, mine, theirs, apps.host())
        return m.text.encode("utf-8") if m else None

    def locked(self):
        return store.locked()

    def after_pull(self, paths):
        root = Path(self.root())
        full = [root / p for p in paths if p.endswith(".ics") and p.count("/") == 1]
        if full:
            try:
                # A quick task put off or cleared on another computer (#4509), and a step added or ticked there (#4488)
                quick.pulled(full)
            except (OSError, ValueError):
                pass
        return [str(Path(p).relative_to(root)) for p in numbering.after_pull(full)] if full else []

    @store.locked()
    def relink(self, moves):
        # An attachment's name in its own task's texts, and its path (<task>.files/<name>) in any other task's
        own, paths = {}, {}
        for old, new in moves.items():
            folder, _, name = old.rpartition("/")
            if folder.endswith(".files"):
                own.setdefault(nfc.nfc(folder)[:-len(".files")] + ".ics", {})[name] = new.rpartition("/")[2]
                paths["/".join(old.split("/")[-2:])] = "/".join(new.split("/")[-2:])
        if not paths:
            return
        anywhere, root = nfc.swapper(paths), Path(self.root())
        for full in sorted(root.glob("*/*.ics")):
            names = own.get(full.relative_to(root).as_posix())
            swap = nfc.swapper({**paths, **names}) if names else anywhere
            try:
                task = ics.Task(full.read_bytes().decode("utf-8"))
            except (OSError, ValueError):
                continue
            changed = False
            for i in task.own():
                line = task.lines[i]
                was = ics.unescape(line.value)
                now = swap(was)
                if now != was:
                    line.value, changed = ics.escape(now), True
            if changed:
                store.save(full, task)

    @store.locked()     # the copy's number is the next free one until it is written
    def keep_both(self, path, data):
        if not path.endswith(".ics"):
            # A list's name renamed on two devices: the Hub's name stays, this one waits in the state folder
            return super().keep_both(path, data)
        folder = path.rsplit("/", 1)[0]
        try:
            task = ics.Task(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return super().keep_both(path, data)
        # A new UID altogether: Tasks finds a task by its UID or the start of it (the short id `tasks list` shows),
        # so a copy whose UID began as the original's would make that short id ambiguous
        task.set("UID", str(uuid.uuid4()))
        full = store.path_for({"path": Path(self.root()) / folder}, task)
        task.set("SUMMARY", "%s (%s)" % (task.get("SUMMARY"), apps.host()))
        # And a number of its own: the original keeps its #N, which a session or a commit may name (#4072)
        old = numbering.number(task)
        if old is not None:
            task.remove(numbering.NUMBER)
            numbering.renumbered(task, old, numbering.highest() + 1, numbering.COPY)
        task.touch()
        store.write(full, str(task))
        return "%s/%s" % (folder, full.name)

    def put_away(self, path):
        if path.count("/") == 2:
            # An attachment of a task deleted on another device: to Tasks' trash beside its task, as there. Gone
            # already when its task was put away first (store.trash takes the task's attachments with it).
            if not os.path.isfile(self.full(path)):
                return self.tidy(path)
            dest = apps.free_path(str(store.TRASH / path))
            Path(dest).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(self.full(path), dest)
            os.utime(dest)
            return self.tidy(path)
        if not path.endswith(".ics"):
            return super().put_away(path)
        # store.trash keeps the list/file layout under Tasks' trash and clears trash older than 30 days
        full = Path(self.full(path))
        store.trash(full)
        if store.is_quick(full.parent):
            try:
                quick.pulled([full])        # its add undone on another computer: off the bar here too (#4509)
            except (OSError, ValueError):
                pass
        self.tidy(path)
