#!/usr/bin/env python3
"""claude-sessions finds the transcript being written now (#3134), and a background session in the window showing it
(#3200): `python3 config/topbar/scripts/claude_sessions_test.py`.

A long conversation Claude Code carried on in new transcripts (each old one ends with a continued-in record, while the
session's record keeps the first id): the sessions bar's last line and Companion's view (config/companion/lib
transcript.py) must come from the newest, and follow it as it grows. claude-sessions runs for real against a made-up
config dir, with hyprctl stubbed to name stand-in processes (named claude, as it looks for them in /proc) as the
sessions' windows.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "claude-sessions")
sys.path.insert(0, os.path.join(HERE, "..", "..", "companion", "lib"))
import transcript  # noqa: E402

FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"
THIRD = "33333333-3333-4333-8333-333333333333"


def stand_in(test, tmp, cwd, env):
    """A process named claude that does nothing: Python by a link of that name, as sleep may be a script for coreutils"""
    link = os.path.join(tmp, "claude")
    if not os.path.lexists(link):
        os.symlink(sys.executable, link)
    proc = subprocess.Popen([link, "-c", "import time; time.sleep(60)"], cwd=cwd, env=env)
    test.addCleanup(proc.wait)
    test.addCleanup(proc.kill)
    return proc


def stub(path, body):
    with open(path, "w") as f:
        f.write(f"#!/bin/sh\n{body}\n")
    os.chmod(path, 0o755)


def line(**kw):
    return json.dumps(kw, separators=(",", ":"), ensure_ascii=False)


def user(text, sid):
    return line(type="user", sessionId=sid, message={"role": "user", "content": text})


def said(text, sid):
    return line(type="assistant", sessionId=sid, message={"role": "assistant", "content": [{"type": "text", "text": text}]})


def tool(name, inp, sid):
    return line(type="assistant", sessionId=sid,
                message={"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": name, "input": inp}]})


def result(text, sid):
    return line(type="user", sessionId=sid,
                message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": text}]})


def chatter(sid, turns, tag):
    """A long conversation with the records a real one has between its messages."""
    out = [line(type="custom-title", customTitle="Project Manager", sessionId=sid),
           line(type="permission-mode", permissionMode="auto", sessionId=sid)]
    for i in range(turns):
        out += [user(f"{tag} question {i}", sid),
                line(type="attachment", sessionId=sid, attachment={"type": "queued_command", "prompt": "3118, 3119"}),
                line(type="queue-operation", operation="enqueue", sessionId=sid),
                tool("Skill", {"skill": "pm"}, sid),
                user('<cross-session-message from="worker">done</cross-session-message>', sid),
                tool("CronCreate", {"cron": "*/30 * * * *", "prompt": "check"}, sid),
                # a big tool result, as a long note read whole
                result("x" * 81000, sid),
                line(type="last-prompt", lastPrompt=f"{tag} question {i}", sessionId=sid),
                said(f"{tag} answer {i}", sid)]
    return out


class Continued(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.conf = os.path.join(self.home, ".claude")
        self.dir = os.path.join(self.tmp, "pm")
        self.folder = os.path.join(self.conf, "projects", "-pm")
        for d in (self.dir, self.folder, os.path.join(self.conf, "sessions")):
            os.makedirs(d)
        self.proc = stand_in(self, self.tmp, self.dir, {**os.environ, "CLAUDE_CONFIG_DIR": self.conf})
        # The session's record names the first transcript, as Claude Code's did
        with open(os.path.join(self.conf, "sessions", f"{self.proc.pid}.json"), "w") as f:
            json.dump({"pid": self.proc.pid, "sessionId": FIRST, "name": "Project Manager", "status": "idle"}, f)
        stubs = os.path.join(self.tmp, "bin")
        os.makedirs(stubs)
        clients = os.path.join(self.tmp, "clients.json")
        with open(clients, "w") as f:
            json.dump([{"address": "0xa1", "pid": self.proc.pid}], f)
        stub(os.path.join(stubs, "hyprctl"), f'cat "{clients}"')
        # A runtime dir of its own: what was read of the transcripts is kept there between the scans
        self.runtime = os.path.join(self.tmp, "run")
        os.makedirs(self.runtime)
        self.env = {**os.environ, "HOME": self.home, "PATH": f"{stubs}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": self.runtime}
        self.env.pop("CLAUDE_CONFIG_DIR", None)

    def write(self, sid, lines):
        path = os.path.join(self.folder, sid + ".jsonl")
        with open(path, "a") as f:
            f.write("\n".join(lines) + "\n")
        return path

    def sessions(self):
        out = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=60, check=True).stdout
        found = json.loads(out)
        self.assertEqual(len(found), 1, out)
        return found[0]

    def test_the_newest_transcript_and_its_growth(self):
        self.write(FIRST, chatter(FIRST, 12, "early") +
                   [line(type="continued-in", sessionId=FIRST, continuedInSessionId=SECOND)])
        self.write(SECOND, chatter(SECOND, 12, "middle") +
                   [line(type="continued-in", sessionId=SECOND, continuedInSessionId=THIRD)])
        newest = self.write(THIRD, chatter(THIRD, 12, "late"))

        found = self.sessions()
        self.assertEqual(found["transcript"], newest)
        self.assertEqual(found["last"], "late answer 11")
        shown = transcript.recent(found["transcript"], found["dir"], found["started"])
        self.assertEqual(shown[-1], {"role": "assistant", "kind": "text", "text": "late answer 11"})

        # A new message shows once it is written (the cache goes by the file's size and time)
        self.write(THIRD, [said("the very latest", THIRD)])
        shown = transcript.recent(found["transcript"], found["dir"], found["started"])
        self.assertEqual(shown[-1]["text"], "the very latest")
        self.assertEqual(self.sessions()["last"], "the very latest")

    def test_what_was_kept_of_a_transcript_goes_with_its_changes(self):
        """The scan keeps each transcript's last line and continuation by its size and time (#5781): both must follow
        a file that grows, is continued, is written anew, or has a half-written line at its end."""
        first = self.write(FIRST, chatter(FIRST, 2, "one"))
        self.assertEqual([self.sessions()["last"] for _ in range(2)], ["one answer 1"] * 2)
        self.assertTrue(os.path.exists(os.path.join(self.runtime, "nightdrive", "claude-sessions.json")))
        onward = line(type="continued-in", sessionId=FIRST, continuedInSessionId=SECOND)
        with open(first, "a") as f:
            f.write(onward[:40])
        second = self.write(SECOND, [said("Done.\n\n✅ Ready  \n\n", SECOND)])
        self.assertEqual(self.sessions()["last"], "one answer 1")
        with open(first, "a") as f:
            f.write(onward[40:] + "\n")
        self.assertEqual((self.sessions()["transcript"], self.sessions()["last"]), (second, "✅ Ready"))
        with open(first, "w") as f:
            f.write(said("anew", FIRST) + "\n")
        self.assertEqual((self.sessions()["transcript"], self.sessions()["last"]), (first, "anew"))

    def test_a_record_or_a_cache_of_another_kind_leaves_the_window(self):
        """Claude Code's record format isn't documented: a field of another type must not take every session and
        Tasks' runs off the bar; nor must a cache that isn't what this version keeps."""
        self.write(FIRST, [said("hello", FIRST)])
        os.makedirs(os.path.join(self.runtime, "nightdrive"))
        for cache in ([1], {os.path.join(self.folder, FIRST + ".jsonl"): 5}, {os.path.join(self.folder, FIRST + ".jsonl"): {}}):
            with open(os.path.join(self.runtime, "nightdrive", "claude-sessions.json"), "w") as f:
                json.dump(cache, f)
            self.assertEqual(self.sessions()["last"], "hello")
        with open(os.path.join(self.conf, "sessions", f"{self.proc.pid}.json"), "w") as f:
            json.dump({"pid": self.proc.pid, "sessionId": FIRST, "name": "x", "statusUpdatedAt": "2026-12-23T10:00:00Z"}, f)
        found = self.sessions()
        self.assertEqual((found["address"], found["dir"], found["name"], found["since"]), ("0xa1", self.dir, "", 0))

    def test_a_project_manager_by_its_name_alone(self):
        """pm, which the PM space and Companion's pinned tiles both read (#3079): the name ends "… Project Manager" or
        "… PM"; a topic that only mentions PM isn't one."""
        record = os.path.join(self.conf, "sessions", f"{self.proc.pid}.json")
        for name, pm in (("Nightdrive Project Manager", True), ("Cold Start PM", True), ("cold start pm ", True),
                         ("#3078 Companion PM-järjestys", False), ("PM order", False), ("Project Manager", False),
                         ("Npm upgrade", False), ("", False)):
            with open(record, "w") as f:
                json.dump({"pid": self.proc.pid, "sessionId": FIRST, "name": name, "status": "idle"}, f)
            self.assertIs(self.sessions()["pm"], pm, name)

    def test_a_continuation_that_is_missing_or_loops(self):
        first = self.write(FIRST, chatter(FIRST, 2, "only") +
                           [line(type="continued-in", sessionId=FIRST, continuedInSessionId=SECOND)])
        self.assertEqual(self.sessions()["transcript"], first)   # SECOND isn't there: stay on what is
        self.write(SECOND, [said("second", SECOND),
                            line(type="continued-in", sessionId=SECOND, continuedInSessionId=FIRST)])
        self.assertIn(self.sessions()["transcript"], (first, os.path.join(self.folder, SECOND + ".jsonl")))

    def test_continued_in_quoted_in_a_message_is_not_followed(self):
        first = self.write(FIRST, [said('{"type":"continued-in","continuedInSessionId":"' + SECOND + '"}', FIRST)])
        self.write(SECOND, [said("elsewhere", SECOND)])
        self.assertEqual(self.sessions()["transcript"], first)


class Background(unittest.TestCase):
    """A background session of Claude Code's daemon (`claude --bg`, a project manager), shown in a window by `claude
    agents` (#3200): the window's claude has no record, the session's process runs under no window. Listed by the window
    with the session's name, PID (its sessions' opener), folder and transcript, as a `claude -n` session is; the sessions
    bar's robot and group, pm-space and Companion's tile go by them."""

    NAME = "Test Project Manager"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.conf = os.path.join(self.home, ".claude")
        self.pm_dir = os.path.join(self.tmp, "pm")
        self.folder = os.path.join(self.conf, "projects", "-pm")
        for d in (self.pm_dir, self.folder, os.path.join(self.conf, "sessions")):
            os.makedirs(d)
        # The window's `claude agents`, started in another folder, and the daemon's session, under no window (its
        # process isn't named claude)
        env = {**os.environ, "CLAUDE_CONFIG_DIR": self.conf}
        self.agents = stand_in(self, self.tmp, self.tmp, env)
        self.bg = subprocess.Popen(["sleep", "60"], cwd=self.pm_dir, env={**env, "NIGHTDRIVE_OPENER_PID": "0"})
        self.addCleanup(self.bg.wait)
        self.addCleanup(self.bg.kill)
        with open(os.path.join(self.folder, FIRST + ".jsonl"), "w") as f:
            f.write(said("the manager's answer", FIRST) + "\n")
        self.record(self.bg.pid, FIRST, self.NAME, kind="bg", cwd=self.pm_dir, procStart=self.start(self.bg.pid))
        stubs = os.path.join(self.tmp, "bin")
        os.makedirs(stubs)
        self.clients = os.path.join(self.tmp, "clients.json")
        self.title("◑ " + self.NAME)
        stub(os.path.join(stubs, "hyprctl"), f'cat "{self.clients}"')
        self.env = {**os.environ, "HOME": self.home, "PATH": f"{stubs}:{os.environ['PATH']}"}
        self.env.pop("CLAUDE_CONFIG_DIR", None)

    @staticmethod
    def start(pid):
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(") ", 1)[1].split()[19]

    def record(self, pid, sid, name, **kw):
        with open(os.path.join(self.conf, "sessions", f"{pid}.json"), "w") as f:
            json.dump({"pid": pid, "sessionId": sid, "name": name, "status": "idle", **kw}, f)

    def title(self, title):
        with open(self.clients, "w") as f:
            json.dump([{"address": "0xa1", "pid": self.agents.pid, "title": title}], f)

    def sessions(self):
        out = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=60, check=True).stdout
        found = json.loads(out)
        self.assertEqual(len(found), 1, out)
        return found[0]

    def test_the_window_is_the_session(self):
        found = self.sessions()
        self.assertEqual((found["address"], found["name"], found["pid"], found["dir"], found["status"]),
                         ("0xa1", self.NAME, self.bg.pid, self.pm_dir, "idle"))
        self.assertEqual(found["transcript"], os.path.join(self.folder, FIRST + ".jsonl"))
        self.assertEqual(found["last"], "the manager's answer")
        # Waiting for you: ✳ before the name, as any session's title
        self.title("✳ " + self.NAME)
        self.assertEqual(self.sessions()["pid"], self.bg.pid)

    def test_only_a_live_background_session_of_that_name(self):
        # The list of sessions, attached to none: the window as before, nameless
        self.title("✳ Claude Code")
        self.assertEqual((self.sessions()["name"], self.sessions()["pid"]), ("", self.agents.pid))
        # A session of that name that isn't a background one: its own window shows it, not this
        self.title("◑ " + self.NAME)
        self.record(self.bg.pid, FIRST, self.NAME, cwd=self.pm_dir)
        self.assertEqual(self.sessions()["name"], "")
        # Its process gone, or its PID now another's (another start time)
        self.record(self.bg.pid, FIRST, self.NAME, kind="bg", cwd=self.pm_dir, procStart="1")
        self.assertEqual(self.sessions()["name"], "")
        self.record(99999999, FIRST, self.NAME, kind="bg", cwd=self.pm_dir)
        os.remove(os.path.join(self.conf, "sessions", f"{self.bg.pid}.json"))
        self.assertEqual(self.sessions()["name"], "")

    def test_the_window_own_record_wins(self):
        # A claude with a record of its own (a `claude -n` session) is that session, whatever its title says
        self.record(self.agents.pid, SECOND, "Another", cwd=self.tmp)
        self.assertEqual((self.sessions()["name"], self.sessions()["pid"]), ("Another", self.agents.pid))


class TasksRuns(unittest.TestCase):
    """Tasks' runs reach the bar however the shell running claude-sessions was started (#3891): the bar's Quickshell
    had a PATH without ~/.local/bin, so `tasks` wasn't found and no run showed. Two runs started the same second (as
    `tasks run` twice in a row) are both listed."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        stubs = os.path.join(self.tmp, "bin")
        local = os.path.join(self.home, ".local", "bin")
        for d in (stubs, local, os.path.join(self.home, ".claude")):
            os.makedirs(d)
        run = {"address": "", "pid": 0, "dir": self.tmp, "started": 1795987896, "status": "busy", "task": 1}
        runs = [dict(run, id=FIRST, name="#1 one"), dict(run, id=SECOND, name="#2 two", task=2, status="waiting")]
        # No windows: only the runs; tasks only in ~/.local/bin, as link.sh puts it
        stub(os.path.join(stubs, "hyprctl"), "echo '[]'")
        stub(os.path.join(local, "tasks"), f"echo '{json.dumps(runs)}'")
        self.env = {"HOME": self.home, "PATH": f"{stubs}:/usr/local/bin:/usr/bin:/bin"}

    def test_runs_without_local_bin_on_path(self):
        out = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=60, check=True).stdout
        self.assertEqual(sorted(r["id"] for r in json.loads(out)), [FIRST, SECOND], out)

    def scan(self):
        got = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=60)
        return got.returncode, got.stdout.strip()

    def test_no_answer_is_not_no_sessions(self):
        """An empty list that is only a failure is an error, so nobody takes it for no sessions (#5954)"""
        stub(os.path.join(self.home, ".local", "bin", "tasks"), "exit 1")
        self.assertEqual(self.scan(), (1, "[]"))
        stub(os.path.join(self.tmp, "bin", "hyprctl"), "exit 1")
        self.assertEqual(self.scan(), (1, ""))

    def test_none_without_tasks(self):
        os.remove(os.path.join(self.home, ".local", "bin", "tasks"))
        self.assertEqual(self.scan(), (0, "[]"))


class TaskPms(unittest.TestCase):
    """A task's session in a window gets its project's PM as pmName (#3981), so the sessions bar groups it beside the PM
    even when nobody here opened it: known by its session id (Tasks' pms), its NIGHTDRIVE_TASK (terminal-or-claude
    --task) or its folder, a task's worktree. A session of none of them has "", and taskOf stays inside the script."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = os.path.join(self.tmp, "home")
        self.conf = os.path.join(self.home, ".claude")
        data = os.path.join(self.tmp, "data")
        worktree = os.path.join(data, "nightdrive", "worktrees", "repo-8", "sub")
        stubs = os.path.join(self.tmp, "bin")
        local = os.path.join(self.home, ".local", "bin")
        for d in (worktree, stubs, local, os.path.join(self.conf, "sessions")):
            os.makedirs(d)
        procs = {"by-id": self.spawn(self.tmp, {}), "by-env": self.spawn(self.tmp, {"NIGHTDRIVE_TASK": "7"}),
                 "by-worktree": self.spawn(worktree, {}), "none": self.spawn(self.tmp, {})}
        self.address = {name: f"0x{i + 1}" for i, name in enumerate(procs)}
        with open(os.path.join(self.conf, "sessions", f"{procs['by-id'].pid}.json"), "w") as f:
            json.dump({"pid": procs["by-id"].pid, "sessionId": FIRST, "name": "#5 five", "status": "idle"}, f)
        clients = os.path.join(self.tmp, "clients.json")
        with open(clients, "w") as f:
            json.dump([{"address": self.address[n], "pid": p.pid} for n, p in procs.items()], f)
        pms = {FIRST: "Alpha PM", "#7": "Beta PM", "#8": "Gamma PM"}
        looks = {FIRST: {"icon": "rocket", "color": "#7198eb"}}   # as if FIRST were a PM: its project's look (#3979)
        stub(os.path.join(stubs, "hyprctl"), f'cat "{clients}"')
        stub(os.path.join(local, "tasks"), f"echo '{json.dumps({'rows': [], 'pms': pms, 'looks': looks})}'")
        self.env = {"HOME": self.home, "XDG_DATA_HOME": data, "PATH": f"{stubs}:/usr/local/bin:/usr/bin:/bin"}

    def spawn(self, cwd, env):
        # Not the caller's NIGHTDRIVE_TASK: a test run from a task's session has one
        clean = {k: v for k, v in os.environ.items() if not k.startswith("NIGHTDRIVE_")}
        return stand_in(self, self.tmp, cwd, {**clean, "CLAUDE_CONFIG_DIR": self.conf, **env})

    def test_each_finds_its_pm(self):
        out = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=60, check=True).stdout
        rows = {r["address"]: r for r in json.loads(out)}
        got = {n: rows[a]["pmName"] for n, a in self.address.items()}
        self.assertEqual(got, {"by-id": "Alpha PM", "by-env": "Beta PM", "by-worktree": "Gamma PM", "none": ""})
        self.assertFalse(any("taskOf" in r for r in rows.values()), out)

    def test_pm_gets_its_projects_look(self):
        out = subprocess.run([SCRIPT], env=self.env, capture_output=True, text=True, timeout=60, check=True).stdout
        rows = {r["address"]: r for r in json.loads(out)}
        got = {n: (rows[a]["projectIcon"], rows[a]["projectColor"]) for n, a in self.address.items()}
        self.assertEqual(got, {"by-id": ("rocket", "#7198eb"), "by-env": ("", ""), "by-worktree": ("", ""),
                               "none": ("", "")})


if __name__ == "__main__":
    unittest.main()
