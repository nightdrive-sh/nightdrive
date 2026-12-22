"""Claude's side of Tasks in demo-home.py's made-up home (#5602): a project with a Project Manager that has talked
with Alex, and a project whose folder is on another computer, with a task's run going on there. Their sessions are
written as Claude Code and Tasks' mirror write them, so the window reads them as it does real ones; nothing runs
Claude and nothing reaches the other computer, which doesn't exist.

The README's pictures (testwin at 1600x1040, scale 1.5, wide enough for the panes beside the list, then resized to
1600x1040), with NIGHTDRIVE_TASKS_SSH=false so nothing tries to reach "mac-mini":
  - tasks-pm.jpg: `testwin --keep --fill HOME -- env NIGHTDRIVE_TASKS_SSH=false qs -p plugins/tasks/app`, the Website
    project opened and its Project Manager shown (⇧M)
  - tasks-page.jpg: the same with #120's worktree made first, for its Try and Land: `testwin … -- env
    NIGHTDRIVE_TASKS_SSH=false sh -c 'docs/screenshots/demo_claude.py worktree "$HOME"; exec qs -p plugins/tasks/app'`
    (python3 before it, full paths), task #120 opened
  - tasks-remote.jpg: the same window, task #130 opened; its run shows as working while `demo_claude.py running HOME`
    keeps a stand-in for its mirror alive (a `sleep` whose arguments read as mirror.py's for the session). Stop it
    only after the window has closed: a run whose mirror is gone gets a real mirror.py started again (remote.revive),
    which NIGHTDRIVE_TASKS_SSH=false keeps from reaching anything
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

PM_SID = "5b1c7e0a-3f52-4d0e-9a61-2c4f8e7d1a90"
RUN_SID = "c8e2a4f1-6d3b-4b7a-8e05-91f3d2a6b7c4"
DONE_SID = "e1f4b6c2-0a9d-4c3e-b7a8-3d5f6e8a2b10"
HOST, THERE = "mac-mini", "~/Projects/photos"

INSIDE = [  # done tasks inside #120, on its page: number, title
    (125, "Dark colours for the code blocks"),
    (126, "The switch works from the keyboard"),
]
LISTS = {   # id: (name, icon, colour, folder)
    "website": ("Website", "globe", "#bb9af7", "~/Projects/website"),
    "photos": ("Photo app", "smartphone", "#7dcfff", f"{HOST}:{THERE}"),
}
TASKS = [   # list, number, title, due in days, session, ready, note
    ("website", 120, "Dark mode for the blog", 0, DONE_SID, True,
     "Follow the reader's system setting, with a switch in the footer. No white flash as a page loads."),
    ("website", 121, "Compress the gallery's images", 1, "", False, "WebP, and lazy loading below the fold."),
    ("website", 122, "Newsletter signup form", 2, "", False, ""),
    ("website", 123, "Fix the broken links on the About page", 3, "", False, ""),
    ("website", 124, "Launch the new site", 4, "", False, "Friday morning, once the gallery is fast."),
    ("photos", 130, "Share sheet crashes on iPad", 0, RUN_SID, False,
     "Sharing more than one photo from an album closes the app on iPad; iPhone is fine."),
    ("photos", 131, "Widget for today's memories", 6, "", False, ""),
    ("photos", 132, "Faster thumbnails in large albums", None, "", False, ""),
]

DO = ("Do task #{n}: {title}\n\n{note}\n\nThis is task #{n} of Nightdrive Tasks (`tasks show {n}` gives it again, with "
      "the tasks inside it), kept there and nowhere else.")
FROM_TASK = "[From the session of task #{n} {title}: answer it with tasks_message {n}.]\n"


class Transcript:
    """A session's lines as Claude Code writes them, each a minute after the last, ending `ago` minutes back"""

    def __init__(self, sid, now, ago):
        self.sid, self.lines, self.start = sid, [], now - dt.timedelta(minutes=ago)

    def _add(self, role, content):
        at = self.start + dt.timedelta(minutes=len(self.lines))
        self.lines.append({"type": role, "sessionId": self.sid, "uuid": f"{self.sid[:8]}-{len(self.lines):04d}",
                           "timestamp": at.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                           "message": {"role": role, "content": content}})

    def user(self, text):
        self._add("user", text)

    def said(self, text):
        self._add("assistant", [{"type": "text", "text": text}])

    def tool(self, name, done=True, **inp):
        tid = f"toolu_{self.sid[:6]}{len(self.lines):04d}"
        self._add("assistant", [{"type": "tool_use", "id": tid, "name": name, "input": inp}])
        if done:
            self._add("user", [{"type": "tool_result", "tool_use_id": tid, "content": "ok"}])

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in self.lines), encoding="utf-8")


def pm_talk(now):
    t = Transcript(PM_SID, now, 50)
    t.user("The new site goes live on Friday. What's left, and what should Claude start on first?")
    t.tool("mcp__nightdrive__tasks_list", list="Website")
    t.said("Five tasks are open. Two of them hold up the launch:\n\n"
           "- **#120 Dark mode for the blog**: small, and nothing else waits for it.\n"
           "- **#121 Compress the gallery's images**: the gallery takes 6 s on a phone now.\n\n"
           "I'd start #120 now and #121 once it's in. The signup form (#122) can come after the launch.")
    t.user("Sounds good, go ahead.")
    t.tool("mcp__nightdrive__tasks_run", task=120)
    t.said("#120 is running. I'll tell you when it's ready to review.")
    t.user(FROM_TASK.format(n=120, title="Dark mode for the blog")
           + "Done: the blog follows the system's dark mode, and the footer has a switch that remembers the choice. "
           "Tested in Firefox and Safari; commit 4e1a9c2.")
    t.tool("mcp__nightdrive__tasks_run", task=121)
    t.said("**#120 is ready to review**: Try opens it beside your own site, and Land takes it in.\n\n"
           "#121 has started on the gallery. After it, only the broken links (#123) are left before Friday.")
    return t


def done_run(now):
    """#120's run whole, as its page shows it (tasks-page.jpg): the work, a question answered, the report"""
    t = Transcript(DONE_SID, now, 40)
    t.user(DO.format(n=120, title="Dark mode for the blog", note=TASKS[0][6]))
    t.tool("Read", file_path="src/styles/theme.css")
    t.tool("Grep", pattern="#[0-9a-f]{6}")
    t.said("The colours are variables already, so dark mode is a second set of them. One thing is yours to pick: "
           "should the footer's switch have two choices, **Light** and **Dark**, or a third, **System**, that goes "
           "back to following the reader's device?")
    t.user("Three, with System as the default.")
    t.tool("Edit", file_path="src/styles/theme.css")
    t.tool("Edit", file_path="src/components/Footer.astro")
    t.tool("Bash", command="npm run build && npm test")
    t.tool("Bash", command="git commit -am 'Blog: dark mode, with a switch in the footer (#120)'")
    t.said("The blog has a dark mode:\n\n"
           "- It follows the reader's system, and changes with it while the page is open.\n"
           "- The footer's switch has System, Light and Dark, and remembers the choice.\n"
           "- Code blocks and the gallery's captions got darker colours of their own.\n\n"
           "The build and all 48 tests pass. **Try** opens it beside your own copy, and **Land in main** takes it in.\n\n"
           "✅ Valmis: #120")
    return t


def remote_run(now):
    t = Transcript(RUN_SID, now, 9)
    t.user(DO.format(n=130, title="Share sheet crashes on iPad", note=TASKS[5][6]))
    t.tool("Grep", pattern="UIActivityViewController")
    t.tool("Read", file_path="Photos/Sharing/ShareSheet.swift")
    t.said(f"Working on {HOST}. The crash is the share sheet's popover: on iPad it needs a source view, and "
           "with several photos selected it's shown from the toolbar, which has none. I'll anchor it to the Share "
           "button and add a UI test for a multi-photo share.")
    t.tool("Edit", file_path="Photos/Sharing/ShareSheet.swift")
    t.tool("Edit", file_path="PhotosUITests/ShareTests.swift")
    t.tool("Bash", done=False, description="Run the UI tests on the iPad simulator",
           command="xcodebuild test -scheme Photos -destination 'platform=iOS Simulator,name=iPad Pro 13-inch (M4)'")
    return t


def ics(n, title, due, today, sid, ready, note, inside=0):
    """inside: the number of the task it is in, where it is done already"""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Nightdrive//Tasks//EN", "BEGIN:VTODO", f"UID:demo-{n}",
             "DTSTAMP:20261201T080000Z", f"CREATED:20261201T09{n % 60:02d}00Z", f"SUMMARY:{title}",
             f"X-NIGHTDRIVE-NUMBER:{n}", "STATUS:" + ("COMPLETED" if inside else "NEEDS-ACTION")]
    if inside:
        lines += [f"RELATED-TO:demo-{inside}", "PERCENT-COMPLETE:100",
                  "COMPLETED:" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")]
    if due is not None:
        lines.append("DUE;VALUE=DATE:" + (today + dt.timedelta(days=due)).strftime("%Y%m%d"))
    if note:
        lines.append("DESCRIPTION:" + note.replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n"))
    if sid:
        lines.append(f"X-NIGHTDRIVE-SESSION:{sid}")
    if ready:
        lines.append("X-NIGHTDRIVE-READY:" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    return "\r\n".join(lines + ["END:VTODO", "END:VCALENDAR"]) + "\r\n"


def tasks(home, today=None):
    home, today = Path(home), today or dt.date.today()
    now = dt.datetime.now(dt.timezone.utc)
    data, conf = home / ".local/share/nightdrive/tasks", home / ".config/nightdrive/tasks"
    runs = home / ".local/state/nightdrive/tasks/runs"
    folders = {}
    for lid, (name, icon, colour, folder) in LISTS.items():
        d = data / lid
        d.mkdir(parents=True, exist_ok=True)
        for f, v in (("displayname", name), ("icon", icon), ("color", colour)):
            (d / f).write_text(v + "\n")
        folders[lid] = folder
    for lid, n, title, due, sid, ready, note in TASKS:
        (data / lid / f"demo-{n}.ics").write_text(ics(n, title, due, today, sid, ready, note), newline="")
    for n, title in INSIDE:
        (data / "website" / f"demo-{n}.ics").write_text(ics(n, title, None, today, "", False, "", 120), newline="")
    (home / "Projects/website").mkdir(parents=True, exist_ok=True)
    conf.mkdir(parents=True, exist_ok=True)
    (conf / "folders.json").write_text(json.dumps(folders, indent=1) + "\n")
    # The button's word is made in Finnish unless the project has its own (landing.default_word): the pictures are English
    (conf / "land-word.json").write_text(json.dumps({"website": "Land in main"}, indent=1) + "\n")
    (conf / "pm.json").write_text(json.dumps({"website": PM_SID}, indent=1) + "\n")
    # Claude Code keeps a session here under its folder's name; Tasks finds it by its id in any of them
    claude = home / ".claude/projects/-home-alex-Projects-website"
    pm_talk(now).write(claude / f"{PM_SID}.jsonl")
    done_run(now).write(claude / f"{DONE_SID}.jsonl")
    # A run on another computer: the mirror's copy of its transcript, and where it runs (remote.files)
    remote_run(now).write(runs / f"{RUN_SID}.transcript.jsonl")
    (runs / f"{RUN_SID}.remote").write_text(f"{HOST}:{THERE}\n")
    (runs / f"{RUN_SID}.settings.json").write_text(json.dumps({"dir": f"{HOST}:{THERE}"}) + "\n")
    # The run's spec: runs.every() lists a session that has one
    (runs / f"{RUN_SID}.json").write_text(json.dumps({"dir": f"{HOST}:{THERE}", "number": 130, "mode": "do"}) + "\n")


def running(home):
    """A stand-in for the run's mirror, so its turn shows as working: pid_check takes a process whose arguments end in
    `mirror.py SID` (the `; :` keeps bash from exec'ing sleep, which would drop them). It only sleeps; its pid goes in the run's pid file of the home testwin copies (call it before)."""
    p = subprocess.Popen(["bash", "-c", "sleep 1800; :", "demo", "mirror.py", RUN_SID], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid = Path(home) / f".local/state/nightdrive/tasks/runs/{RUN_SID}.pid"
    pid.write_text(f"{p.pid}\n")
    # Its turn's start is the file's time (runs.started): some minutes back, as the transcript has it
    then = time.time() - 8 * 60
    os.utime(pid, (then, then))
    return p.pid


def worktree(home):
    """#120's worktree and branch, with its change committed, so the task has its Try and Land. A git worktree's
    paths are absolute, so it is made in the home testwin copied (its $HOME), before the window opens"""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "plugins/tasks/lib"))
    import worktree as wt
    if not Path(home).parent.name.startswith("nd-testwin-") or wt.ROOT != Path(home) / ".local/share/nightdrive/worktrees":
        raise SystemExit("Only in testwin's throwaway home: it makes a repo in ~/Projects/website.")
    site = Path(home) / "Projects/website"

    def commit(where, text):
        wt.git(where, "add", "-A")
        wt.git(where, "-c", "user.name=Alex Rivera", "-c", "user.email=alex@example.com", "commit", "-qm", text)

    wt.git(site, "init", "-qb", "main")
    commit(site, "The site")
    there = Path(wt.ensure(str(site), 120, "demo-120"))
    (there / "theme.css").write_text("@media (prefers-color-scheme: dark) { :root { --paper: #16161e; } }\n")
    commit(there, "Blog: dark mode, with a switch in the footer (#120)")
    return there


if __name__ == "__main__":
    if sys.argv[1:2] == ["running"] and len(sys.argv) == 3:
        print(running(sys.argv[2]))
    elif sys.argv[1:2] == ["worktree"] and len(sys.argv) == 3:
        print(worktree(sys.argv[2]))
    else:
        sys.exit(__doc__)
