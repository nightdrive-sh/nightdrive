"""A reminder's Done and Later from the phone's notification (#4498; protocol.md › Push › A reminder's buttons).

The push of a reminder (pushwatch.py's remind.came) carries its id, and the app's notification has the desktop card's
buttons: Done, and Later's 15 min, 1 h and Tomorrow 9:00. A press runs in the background, the app never opening, as

  POST /api/remind/ID/done                                    remind done ID
  POST /api/remind/ID/later  {"choice": "15"|"60"|"tomorrow"}  remind later ID CHOICE

the same commands the banner runs (quickshell/RemindOpen.qml), and its banner leaves the desktop too, as when it is
answered there. Answers {ok, reminder}, 404 when it isn't open any more (done elsewhere, or never came), 400 for a bad
id or choice, 500 when remind failed (a Later whose timer didn't start: it stays open).
"""
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.realpath(__file__))
REMIND = os.path.realpath(os.path.join(HERE, "../../hypr/scripts/remind"))
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")         # remind_open.ID
CHOICES = ("15", "60", "tomorrow")                # remind_open.LATER and tomorrow, RemindOpen.laterChoices
TIMEOUT = 15                                      # seconds: remind takes the timers' lock and may start a timer


def run(args):
    """remind with args → (exit code, stdout, stderr). The tests put their own in place."""
    p = subprocess.run([REMIND, *args], capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr


def dismiss(rid):
    """Its banner off the desktop, if it is up (RemindToast.qml's dismiss): answered on the phone. Never waits long,
    and a desktop without Quickshell has none to take away."""
    try:
        subprocess.run(["qs", "ipc", "call", "remind", "dismiss", rid], capture_output=True, timeout=5,
                       stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


class Remind:
    def __init__(self, run=run, dismiss=dismiss):
        self.run, self.dismiss = run, dismiss

    def post(self, parts, body):
        """POST /api/remind/ID/done | later → (status, answer)"""
        if len(parts) != 2 or parts[1] not in ("done", "later"):
            return 404, {"error": "No such request"}
        rid, what = parts
        if not ID.fullmatch(rid):
            return 400, {"error": "No such reminder"}
        args = [what, rid]
        if what == "later":
            choice = body.get("choice") if isinstance(body, dict) else None
            if choice not in CHOICES:
                return 400, {"error": "Later: 15, 60 or tomorrow"}
            args.append(choice)
        code, out, err = self.run(args + ["--json"])
        if code != 0:
            why = err.strip() or "remind failed"
            return (404 if why.startswith("No open reminder") else 500), {"error": why}
        self.dismiss(rid)
        try:
            data = json.loads(out)
        except ValueError:
            data = {}
        # done answers {done: the open one}, later the waiting one itself
        r = data.get("done", data) if isinstance(data, dict) else {}
        return 200, {"ok": True, "reminder": {"id": rid, "message": r.get("message", ""), "at": r.get("at")}}


class Demo(Remind):
    """The demo's (and the app's simulator test's): answers as the computer would, and says so on stdout, which the
    test reads. The demo's reminder ids are made up, so any is taken."""

    def __init__(self):
        super().__init__(run=self._run, dismiss=lambda rid: None)

    def _run(self, args):
        print(f"companion: remind: {' '.join(args[:-1])}", flush=True)
        return 0, json.dumps({"id": args[1], "message": "", "at": None}), ""
