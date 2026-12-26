"""The demo's Today view (todayview.py): the desktop's own rules (plugins/today/lib/gather.py) over the demo's tasks, quick
tasks, Inbox and sessions, with made-up mail and suggestions; no app of the computer's is asked."""
import datetime as dt
import importlib.util

import todayview

MAIL = [(-1, "Anna Example", "The offer for the kitchen"), (-3, "Library", "Your loans are due on Friday"),
        (-26, "Sam Sample", "Re: Photos from the weekend")]
UNREAD = 5              # two more than the rows
SUGGESTIONS = [(4110, "Return the library books", "The library is open today, and it is on the way to the dentist."),
               (4109, "Pay the electricity bill", "A minute's work, and it is due in a few days.")]


def gather():
    spec = importlib.util.spec_from_file_location("nightdrive_today_gather", todayview.REPO / "plugins/today/lib/gather.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def as_listed(t, lists, today):
    """A task of the page's as `tasks list --json` has it, as far as gather.py reads it"""
    return {"id": t["uid"], "number": t["number"], "title": t["title"], "due": t["due"], "list": lists.get(t["list"], ""),
            "overdue": bool(t["due"]) and t["due"][:10] < today, "plan_ready": bool(t["plan_at"]),
            "ready": bool(t["ready_at"]), "waiting": t["waiting"], "rank": t["rank"], "order": t["order"]}


class Demo(todayview.Computer):
    def __init__(self, tasks, live, inbox, sessions):
        super().__init__()
        self.tasks, self.live, self.inbox, self.sessions = tasks, live, inbox, sessions

    def installed(self):
        return self.tasks is not None       # a copy of Companion without the repo beside it has no gather.py either

    def fetch(self):
        g, now = gather(), dt.datetime.now().astimezone()
        today, seen = now.date().isoformat(), self.tasks.read()
        lists = {x["id"]: x["name"] for x in seen["lists"]}
        listed = sorted((as_listed(t, lists, today) for t in seen["tasks"] if not t["done"]),
                        key=lambda t: (not t["due"], t["due"] or "", t["rank"], t["order"], t["number"] or 0))    # cli.py by_due
        waiting = [s for s in self.sessions.look() if s["state"] != "working"]
        status = {True: "asking", False: "waiting"}
        return {
            "date": today, "sources": ["events", "inbox", "mail", "needs", "quick", "sessions", "tasks"], "errors": {},
            "tasks": g.tasks({"tasks": [t for t in listed if t["due"] and t["due"][:10] <= today]}),
            "needs": g.needs({"tasks": listed}),
            "quick": g.quick({"rows": [q | {"app": {"name": q["app"]}} for q in self.live.read()["quick"]]}),
            "mail": {"total": UNREAD, "threads": [
                {"date": (now + dt.timedelta(hours=h)).isoformat(timespec="minutes"), "authors": who, "subject": what}
                for h, who, what in MAIL]},
            "inbox": g.inbox({"messages": [m | {"from": {"name": m["from"].get("name") or m["from"].get("app") or ""}}
                                           for m in self.inbox.list()["messages"] if not m["read"]]}),
            "sessions": [{"id": s["id"], "name": s["name"] or s["project"], "window": s["id"], "task": s.get("task") or 0,
                          "status": "done" if s.get("done") else
                          status[bool(s["state"] == "permission" or s.get("asks") or s.get("question"))]} for s in waiting],
            "settings": {"suggest": True},
            "suggestions": {"suggestions": [{"task": n, "title": t, "why": w} for n, t, w in SUGGESTIONS]}}
