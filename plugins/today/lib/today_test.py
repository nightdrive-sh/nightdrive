#!/usr/bin/env python3
"""Today's review, suggestions and settings (#3287): `.github/ci/check.py --test plugins/today/lib/today_test.py`.

Each source's command is a stand-in in the throwaway home's ~/.local/bin that prints a fixture, so nothing here reads
the user's calendar, tasks, mail or bus; Claude is a function given to suggest(), never the real one.
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

DAY = "2026-12-07"
EVENTS = {"events": [
    {"uid": "b", "calendar": "c", "calendar_name": "Work", "color": "#f00", "title": "Standup", "start": DAY + "T09:30",
     "end": DAY + "T09:45", "all_day": False, "location": "", "meeting": {"url": "https://meet.example/x"}},
    {"uid": "a", "calendar": "c", "calendar_name": "Family", "color": "#0f0", "title": "Bin day", "start": DAY,
     "end": DAY, "all_day": True, "location": "", "meeting": None}]}
TODAY_TASKS = {"tasks": [
    {"number": 1, "id": "1", "title": "Pay the invoice", "due": "2026-12-05", "due_label": "5.12.", "overdue": True,
     "list": "Home"},
    {"number": 2, "id": "2", "title": "Look at the release", "due": DAY, "ready": "2026-12-07T08:00", "list": "Work"}]}
OPEN_TASKS = {"tasks": [
    TODAY_TASKS["tasks"][1],
    {"number": 3, "id": "3", "title": "Answer the question", "waiting": "Which colour?", "list": "Work"},
    {"number": 4, "id": "4", "title": "Write the docs", "list": "Work", "priority": "high", "note": "a\n  long   note"},
    {"number": 5, "id": "5", "title": "Paint the fence", "list": "Home", "due": "2026-12-20"},
    {"number": 6, "id": "6", "title": "Due today", "list": "Home", "due": DAY},
    # Ready, but it needs you only tonight (#4487): out of Needs you till then
    {"number": 7, "id": "7", "title": "Print the cube", "list": "Home", "due": "2999-01-01T18:00",
     "ready": "2026-12-07T08:00"}]}
MAIL = {"total": 12, "threads": [{"id": "thread:1", "date": DAY + "T07:00+02:00", "authors": "Matti", "subject": "Hi",
                                  "messages": 1, "tags": ["unread"]}]}
INBOX = {"messages": [{"id": "m1", "title": "Build done", "at": DAY + "T06:00", "from": {"name": "#9 Build"},
                       "task": 9}]}
SESSIONS = {"signals": [
    {"ts": 2, "data": {"id": "s1", "name": "#7 Fix", "task": 7, "status": "asking", "window": "0x1"}},
    {"ts": 3, "data": {"id": "s2", "name": "Chat", "task": 0, "status": "working"}},
    {"ts": 1, "data": {"id": "s3", "name": "#8 Done", "task": 8, "status": "done"}}]}


QUICK = {"rows": [{"id": "q1", "kind": "later", "title": "Anna: the offer", "app": {"name": "Mail"}, "cmd": "",
                   "icon": "mail"},
                  {"id": "step:u:s1", "kind": "step", "title": "Update the Hub", "app": {"name": "Tasks"},
                   "task": {"number": 7, "title": "Ship it"}, "cmd": "nightdrive hub update"}]}


def stand_in(bindir, name, cases):
    """A command printing a fixture by its arguments: cases [(word in the arguments, JSON)], the first that matches."""
    lines = ["#!/bin/sh", 'args="$*"']
    for word, out in cases:
        lines.append(f"case \"$args\" in *{word}*) cat <<'JSON'\n{json.dumps(out)}\nJSON\nexit 0;; esac")
    lines.append('echo "no fixture for $args" >&2; exit 1')
    path = os.path.join(bindir, name)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o755)


class Base(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        self.bin = os.path.join(self.home, ".local/bin")
        os.makedirs(self.bin)
        self.env = dict(os.environ)
        os.environ.update({"HOME": self.home, "PATH": "/usr/bin:/bin", "XDG_CONFIG_HOME": self.home + "/.config",
                           "XDG_CACHE_HOME": self.home + "/.cache"})
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self.env)))
        stand_in(self.bin, "calendar", [("events", EVENTS)])
        stand_in(self.bin, "tasks", [("today", TODAY_TASKS), ("open", OPEN_TASKS), ("quick", QUICK)])
        stand_in(self.bin, "nightmail", [("unread", MAIL)])
        stand_in(self.bin, "inbox", [])
        stand_in(self.bin, "nightdrive", [("inbox", INBOX), ("session.status", SESSIONS)])
        import gather, settings, suggest  # noqa: E401
        self.gather, self.settings, self.suggest = gather, settings, suggest


class GatherTest(Base):
    def test_every_source(self):
        g = self.gather.gather(DAY)
        self.assertEqual(g["errors"], {})
        self.assertEqual(g["sources"], ["events", "inbox", "mail", "needs", "quick", "sessions", "tasks"])
        self.assertEqual([e["title"] for e in g["events"]], ["Bin day", "Standup"])   # all-day first
        self.assertEqual(g["events"][1]["meeting"], "https://meet.example/x")
        self.assertEqual([t["number"] for t in g["tasks"]], [1])        # the ready one is Needs you's
        self.assertEqual([(t["number"], t["state"]) for t in g["needs"]], [(3, "waiting"), (2, "ready")])
        self.assertEqual(g["needs"][0]["why"], "Which colour?")
        self.assertEqual((g["mail"]["total"], g["mail"]["threads"][0]["authors"]), (12, "Matti"))
        self.assertEqual((g["inbox"]["unread"], g["inbox"]["messages"][0]["from"]), (1, "#9 Build"))
        self.assertEqual([s["id"] for s in g["sessions"]], ["s1", "s3"])   # working left out, asking first
        self.assertEqual(self.gather.summary(g),
                         "2 events · 1 task · 2 need you · 2 quick tasks · 12 unread · 1 in Inbox · 1 session waiting")
        # Quick tasks (#4493): a Later one by its app, a step by its task
        self.assertEqual([(q["title"], q["source"], q["icon"]) for q in g["quick"]],
                         [("Anna: the offer", "Mail", "mail"), ("Update the Hub", "#7 Ship it", "")])

    def test_needs_you_waits_for_its_due(self):
        # #4487: Ready with a due later today is out of Needs you, and comes as its time does; a day's due doesn't hide
        t = {"ready": "x", "due": DAY + "T18:00"}
        self.assertEqual(self.gather.needs_now(t, DAY + "T16:00"), "")
        self.assertEqual(self.gather.needs_now(t, DAY + "T18:00"), "ready")
        self.assertEqual(self.gather.needs_now({"waiting": "Why", "due": DAY}, DAY + "T08:00"), "waiting")
        self.assertEqual(self.gather.needs_now({"waiting": "Why", "due": "2026-12-08"}, DAY + "T08:00"), "")

    def test_missing_and_failing(self):
        os.remove(os.path.join(self.bin, "nightmail"))
        stand_in(self.bin, "calendar", [])          # fails: no fixture
        g = self.gather.gather(DAY)
        self.assertNotIn("mail", g["sources"])
        self.assertNotIn("mail", g)
        self.assertIn("no fixture", g["errors"]["events"])
        self.assertEqual(self.gather.summary({"sources": []}), "A clear day")
        # What failed is said, not counted as none (#4796)
        self.assertTrue(self.gather.summary(g).endswith(" · couldn't read calendar"), self.gather.summary(g))
        self.assertEqual(self.gather.summary({"errors": {"events": "x", "tasks": "y", "needs": "y"}}),
                         "Couldn't read calendar, tasks")

    def test_failed_tasks_are_no_light_day(self):
        """`tasks list` failing or slow isn't a day without tasks: no Claude on it, nothing kept for the day (#4796)."""
        stand_in(self.bin, "tasks", [("open", OPEN_TASKS), ("quick", QUICK)])     # today's view fails
        g = self.gather.gather(DAY)
        self.assertIn("tasks", g["errors"])
        self.assertFalse(self.suggest.light(g, 3))
        self.assertFalse(self.suggest.light({"sources": ["tasks"], "errors": {"tasks": "no answer in 8 s"}}, 3))
        self.suggest.allowed = lambda area: True
        self.assertEqual(self.suggest.suggest(g=g, ask=lambda t: self.fail("Claude was asked"))["state"], "not-light")
        self.assertIsNone(self.suggest.read(DAY))


class SuggestTest(Base):
    def test_light_candidates_and_answer(self):
        g = self.gather.gather(DAY)
        self.assertTrue(self.suggest.light(g, 3))
        self.assertFalse(self.suggest.light(g, 1))
        cands = self.suggest.candidates(DAY)
        # Not due by today, not Needs you's; high priority first, then those without a day
        self.assertEqual([c["task"] for c in cands], [4, 5])
        self.assertEqual(cands[0]["note"], "a long note")
        asked = []

        def claude(text):
            asked.append(text)
            return '```json\n{"suggestions": [{"task": 4, "title": "Docs", "why": "High."}, {"task": 99}]}\n```'

        self.suggest.allowed = lambda area: True
        r = self.suggest.suggest(g=g, ask=claude)
        self.assertEqual(r["state"], "ready")
        self.assertEqual([(x["task"], x["title"], x["task_title"]) for x in r["suggestions"]],
                         [(4, "Docs", "Write the docs")])
        self.assertIn('"Paint the fence"', asked[0])
        self.assertIn("Standup", asked[0])
        # Kept for the day: no second question
        self.assertEqual(self.suggest.suggest(g=g, ask=lambda t: self.fail("asked twice"))["suggestions"],
                         r["suggestions"])

    def test_off_heavy_no_access_and_failure(self):
        g = self.gather.gather(DAY)
        never = lambda t: self.fail("Claude was asked")  # noqa: E731
        self.suggest.allowed = lambda area: True
        self.settings.write(few=1)
        self.assertEqual(self.suggest.suggest(g=g, ask=never)["state"], "not-light")
        self.settings.write(few=5, suggest=False)
        self.assertEqual(self.suggest.suggest(g=g, ask=never)["state"], "off")
        self.settings.write(suggest=True)
        self.suggest.allowed = lambda area: area != "tasks"
        self.assertEqual(self.suggest.suggest(g=g, ask=never)["state"], "no-access")
        self.suggest.allowed = lambda area: area != "calendar"
        r = self.suggest.suggest(g=g, force=True, ask=lambda t: "I can't")
        self.assertEqual(r["state"], "failed")
        self.assertIn("no JSON", r["error"])
        # The calendar not allowed: its events stay out of the prompt
        asked = []
        self.suggest.suggest(g=g, force=True, ask=lambda t: asked.append(t) or '{"suggestions": []}')
        self.assertNotIn("Standup", asked[0])


class SettingsTest(Base):
    def test_defaults_and_bounds(self):
        self.assertEqual(self.settings.read(), {"suggest": True, "few": 3})
        self.assertEqual(self.settings.write(few=99)["few"], self.settings.FEW_MAX)
        with open(self.settings.path(), "w") as f:
            f.write('{"suggest": "yes", "few": true}')
        self.assertEqual(self.settings.read(), {"suggest": True, "few": 3})

    def test_writers_side_by_side_keep_both(self):
        """Save changing both settings ran two `today set` at once: each read, changed and wrote, and one change was
        lost or the file broken (#4796). Under the lock both stay, round after round."""
        import subprocess
        cli = [sys.executable, "-I", os.path.join(HERE, "cli.py"), "set"]
        os.makedirs(os.path.dirname(self.settings.path()))
        for i in range(15):
            with open(self.settings.path(), "w") as f:
                json.dump({"suggest": True, "few": 3}, f)
            procs = [subprocess.Popen(cli + ["suggest", "off"], stdout=subprocess.DEVNULL),
                     subprocess.Popen(cli + ["few", str(5 + i % 3)], stdout=subprocess.DEVNULL)]
            self.assertEqual([p.wait(timeout=20) for p in procs], [0, 0])
            with open(self.settings.path()) as f:
                self.assertEqual(json.load(f), {"suggest": False, "few": 5 + i % 3})
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.settings.path())) if n.endswith(".tmp")], [])

    def test_set_both_in_one(self):
        import cli
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["set", "suggest", "off", "few", "5"]), 0)
        self.assertEqual(self.settings.read(), {"suggest": False, "few": 5})
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["set", "few"])


class InviteTest(Base):
    def test_data(self):
        import invite
        d = invite.data(self.gather.gather(DAY))
        self.assertEqual((d["date"], d["events"], d["mail"], d["sessions"]), (DAY, "2", "12", "1"))
        self.assertTrue(all(isinstance(v, str) for v in d.values()))

    def test_notification_without_a_bus(self):
        """No bus (an empty runtime dir): `signals emit --or-notify` shows today.morning's notification itself, from the
        catalogue's template, here to a stand-in for notify-send that writes its arguments down."""
        import invite
        shown = os.path.join(self.home, "shown")
        stand_in = os.path.join(self.home, "notify")
        with open(stand_in, "w") as f:
            f.write('#!/bin/sh\nprintf "%s|" "$@" >> "' + shown + '"\n')
        os.chmod(stand_in, 0o755)
        os.makedirs(os.path.join(self.home, "run"))
        os.environ.update({"XDG_RUNTIME_DIR": os.path.join(self.home, "run"), "NIGHTDRIVE_RULES_NOTIFY": stand_in,
                           "NIGHTDRIVE_RULES_DIRECT": "1"})
        self.settings.write(few=0)          # not a light day: no suggestions started
        d, code = invite.invite()
        self.assertEqual(code, 1)           # not sent: shown here instead
        # With buttons it is shown by a runner of its own, which waits for the click: it comes a moment later
        end = time.monotonic() + 10
        while not os.path.exists(shown) and time.monotonic() < end:
            time.sleep(0.05)
        time.sleep(0.1)
        with open(shown) as f:
            got = f.read()
        self.assertIn("|Good morning|" + d["summary"] + "|", got)


class CommandTest(Base):
    def test_open_without_arguments(self):
        """`today` alone (the launcher's Exec) starts the window: under set -u its open had no $1 and stopped
        before qs. qs is a stand-in that writes its arguments down; no window is made. Since kit/app.sh's open waits
        for the window to answer over IPC (#4774), the stand-in answers `ipc show` with Today's target, as the app's
        IpcHandler would."""
        import subprocess
        called = os.path.join(self.home, "qs-called")
        with open(os.path.join(self.bin, "qs"), "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "' + called + '"\n'
                    'case " $* " in *" ipc "*" show "*) echo "target today" ;; esac\n')
        os.chmod(os.path.join(self.bin, "qs"), 0o755)
        today = os.path.join(HERE, "..", "bin", "today")
        env = {"HOME": self.home, "PATH": self.bin + ":/usr/bin:/bin"}
        p = subprocess.run([today], env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 0, p.stderr)
        end = time.monotonic() + 5            # setsid -f returns before the stand-in has written
        while not os.path.exists(called) and time.monotonic() < end:
            time.sleep(0.05)
        with open(called) as f:
            calls = f.read()
        self.assertIn("-p " + os.path.realpath(os.path.join(HERE, "..", "app")), calls)


if __name__ == "__main__":
    unittest.main()
