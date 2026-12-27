"""What a session's own view shows from its transcript (transcript.py recent): your prompts, also one given while it
worked (#3147), Claude's texts and its tool calls, in the order they came, each call named to read and marked when it
failed, was denied or is still at work (#3218). The records are shaped as Claude Code
writes them (a mid-turn prompt is an attachment of type queued_command, not a user's message).

    python3 config/companion/lib/transcript_test.py
"""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import transcript  # noqa: E402


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def claude(*items):
    return {"type": "assistant", "message": {"role": "assistant", "content": list(items)}}


def queued(prompt, origin="human", mode="prompt"):
    return {"type": "attachment", "isSidechain": False,
            "attachment": {"type": "queued_command", "prompt": prompt, "commandMode": mode,
                           "origin": {"kind": origin}, "humanTurn": True}}


class CacheTest(unittest.TestCase):
    def test_only_the_last_transcripts_are_kept(self):
        paths = []
        for i in range(3):
            fd, path = tempfile.mkstemp(suffix=".jsonl")
            self.addCleanup(os.remove, path)
            os.close(fd)
            paths.append(path)
        with mock.patch.object(transcript, "KEPT", 2), mock.patch.object(transcript, "_cache", transcript.OrderedDict()):
            for path in paths[:2] + paths[:1] + paths[2:]:
                transcript.last(path, "/nowhere", time.time())
            self.assertEqual(list(transcript._cache), [paths[0], paths[2]])


class RecentTest(unittest.TestCase):
    def recent(self, *entries):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "w") as f:
            f.write("cut by the seek\n")         # the first line read is left out, as a tail's would be
            for e in entries:
                f.write(json.dumps(e) + "\n")
        return [(e["role"], e["kind"], e["text"]) for e in transcript.recent(path, "/nowhere", time.time())]

    def test_a_prompt_given_mid_turn_shows_where_it_was_read_in(self):
        tool = {"type": "tool_use", "name": "Bash", "input": {"command": "make"}}
        self.assertEqual(self.recent(
            user("Build it"),
            claude(tool),
            {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "ok"}]}},
            queued("Also run the tests"),
            claude({"type": "text", "text": "Running them too."}),
        ), [
            ("user", "text", "Build it"),
            ("assistant", "tool", "Bash: make"),
            ("user", "text", "Also run the tests"),
            ("assistant", "text", "Running them too."),
        ])

    def test_one_with_an_image_shows_its_words(self):
        prompt = [{"type": "text", "text": "[Image #4] the lights are black"},
                  {"type": "image", "source": {"type": "base64", "data": "AAAA"}}]
        self.assertEqual(self.recent(queued(prompt)), [("user", "text", "[Image #4] the lights are black")])

    def test_not_another_sessions_message_nor_a_task_notice(self):
        self.assertEqual(self.recent(
            queued('<cross-session-message from="x">hi</cross-session-message>', origin="peer"),
            queued("<task-notification>done</task-notification>", origin="task-notification",
                   mode="task-notification"),
            {"type": "attachment", "attachment": {"type": "date", "date": "2026-11-19"}},
        ), [])

    def test_a_message_given_mid_turn_on_stdin(self):
        # claude -p --input-format stream-json (Tasks' runs, #4308) writes it with no origin, where it was read in
        # (as Claude Code 2.1 did in the spike); a task notice given the same way still isn't yours
        def given(prompt, mode="prompt"):
            return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": prompt,
                                                         "commandMode": mode, "rowSource": "local"}}
        self.assertEqual(self.recent(
            user("Sleep three times"),
            claude({"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "sleep 5"}}),
            given("What is 17*3?"),
            claude({"type": "text", "text": "51."}),
            given("<task-notification>done</task-notification>", mode="task-notification"),
        ), [("user", "text", "Sleep three times"), ("assistant", "tool", "Bash: sleep 5"),
            ("user", "text", "What is 17*3?"), ("assistant", "text", "51.")])

    def test_not_a_compactions_summary(self):
        # Claude Code's auto-compact (a project manager's window, Tasks' pm.py) writes its summary as a user's message
        summary = dict(user("This session is being continued from a previous conversation…"), isCompactSummary=True)
        self.assertEqual(self.recent(
            {"type": "system", "subtype": "compact_boundary", "content": "Conversation compacted"},
            summary, user("Go on")), [("user", "text", "Go on")])

    def test_another_sessions_message_apart_from_yours(self):
        # Tasks' handoff.sender's line goes to Claude only: the thread has who, and the message after it (#3938)
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "w") as f:
            for e in ("cut by the seek",
                      user("[From the session of task #3927 Tasks: notes (rebase): answer it with tasks_message 3927.]"
                           "\n\n#3927 landed in dev.\n\nAll done."),
                      queued("[From Deck's project manager: answer it with tasks_pm_message Deck.]\n\nGo on."),
                      user('[From the Claude session "notes": answer it with SendMessage to "notes".]\n\nHi'),
                      user("[From another Claude session.]\n\nHello"),
                      user("[From the session of task #5: answer it with tasks_message 6.]\n\nNot its own line"),
                      user("[From the session of task #5 x: answer it with tasks_message 5.] glued")):
                f.write((e if isinstance(e, str) else json.dumps(e)) + "\n")
        self.assertEqual([(e["text"], e.get("from")) for e in transcript.recent(path, "/nowhere", time.time())], [
            ("#3927 landed in dev.\n\nAll done.", {"kind": "task", "task": 3927, "title": "Tasks: notes (rebase)"}),
            ("Go on.", {"kind": "pm", "project": "Deck"}),
            ("Hi", {"kind": "session", "name": "notes"}),
            ("Hello", {"kind": "session"}),
            ("[From the session of task #5: answer it with tasks_message 6.]\n\nNot its own line", None),
            ("[From the session of task #5 x: answer it with tasks_message 5.] glued", None),
        ])


    def test_not_a_pms_line_of_what_the_user_did(self):
        # Tasks' pm_news line (#4370) goes to Claude only, before what was written or a report; a lone one shows nothing
        news = "[Since your last turn: #2 done; #1 landed in dev.]"
        self.assertEqual([l["text"] for l in transcript.said_lines(news + "\n\nNext")], ["Next"])
        lines = transcript.said_lines(news + "\n\n[From another Claude session.]\n\nHello")
        self.assertEqual([(l["text"], l.get("from")) for l in lines], [("Hello", {"kind": "session"})])
        self.assertEqual(transcript.said_lines(news), [])
        self.assertEqual([l["text"] for l in transcript.said_lines(news + " glued")], [news + " glued"])

    def test_a_long_message_keeps_its_pictures(self):
        """#6110: the words are cut, the marks of the files after them aren't"""
        a, b = "[Image: /tmp/a b.png]", "[File: /tmp/notes.pdf]"
        most = transcript.LONG
        for words, shown in (("x" * (most + 500), "x" * most),              # the marks past the cut
                             ("x" * (most - 10), "x" * (most - 10)),        # the cut inside the first one
                             ("x" * (most - 2 - len(a)), "x" * (most - 2 - len(a)))):   # between the two
            got = transcript.said_line(f"{words}\n\n{a}\n\n{b}")["text"]
            self.assertEqual(got, f"{shown}\n\n{a}\n\n{b}")
            self.assertEqual(transcript.cut(got), got)
        got = transcript.said_line(f"[From another Claude session.]\n\n{'x' * (most + 1)} {a}")
        self.assertEqual((got["text"], got["from"]), ("x" * most + "\n\n" + a, {"kind": "session"}))
        self.assertEqual(transcript.cut("x" * (most + 1)), "x" * most)
        self.assertEqual(transcript.cut("x" * (most - 5) + "[Image: not a path"), "x" * (most - 5) + "[Imag")
        self.assertLessEqual(len(transcript.cut((a + "\n") * 5000)), 3 * most)    # nor without end


def call(cid, name, **inp):
    return claude({"type": "tool_use", "id": cid, "name": name, "input": inp})


def result(cid, content="ok", error=None):
    item = {"type": "tool_result", "tool_use_id": cid, "content": content}
    if error is not None:
        item["is_error"] = error
    return {"type": "user", "message": {"role": "user", "content": [item]}}


class StepsTest(unittest.TestCase):
    """A step's name to read, and its outcome from its result (#3218)."""
    def steps(self, *entries):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "w") as f:
            f.write("cut by the seek\n")
            for e in entries:
                f.write(json.dumps(e) + "\n")
        return [(e["text"], e.get("status")) for e in transcript.recent(path, "/nowhere", time.time())
                if e["kind"] == "tool"]

    def test_mcp_tools_read_as_their_app_and_what_they_do(self):
        self.assertEqual(self.steps(
            call("a", "mcp__claude_ai_Dashboard__log_add", title="Done"), result("a"),
            call("b", "mcp__nightdrive__inbox_update", id=3), result("b"),
            call("c", "mcp__easel__chart"), result("c"),
        ), [("Dashboard: log add", None), ("Inbox: update", None), ("Easel: chart", None)])

    def test_a_command_without_its_cd(self):
        self.assertEqual(self.steps(
            call("a", "Bash", command="cd ~/Projects/deck && cargo test"), result("a"),
            call("b", "Bash", command='cd "/tmp/a b"; ls'), result("b"),
            call("c", "Bash", command="make && cd out"), result("c"),
        ), [("Bash: cargo test", None), ("Bash: ls", None), ("Bash: make && cd out", None)])

    def test_skill_and_message_say_which(self):
        self.assertEqual(self.steps(
            call("a", "Skill", skill="run"), result("a"),
            call("b", "SendMessage", to="Nightdrive Project Manager", message="hi"), result("b"),
        ), [("Skill: run", None), ("SendMessage: Nightdrive Project Manager", None)])

    def test_a_failed_step_a_denied_one_and_one_still_at_work(self):
        self.assertEqual(self.steps(
            call("a", "Bash", command="cargo test"), result("a", "Exit code 101\nfailures: 2", True),
            call("b", "Bash", command="rm -rf target"),
            result("b", "The user doesn't want to proceed with this tool use. The tool use was rejected", True),
            call("c", "Edit", file_path="src/a.rs"),
            result("c", [{"type": "text", "text": "Permission for this command was denied by a built-in Claude Code "
                                                  "safety check, not by the user."}], True),
            call("d", "Read", file_path="src/b.rs"), result("d", "fn main", False),
            call("e", "Bash", command="cargo build"),
        ), [("Bash: cargo test", "error"), ("Bash: rm -rf target", "denied"), ("Edit: src/a.rs", "denied"),
            ("Read: src/b.rs", None), ("Bash: cargo build", "running")])


class WholeTest(unittest.TestCase):
    """A task's thread in Tasks (transcript.whole, #3917): all of it, its questions and their answers as said."""
    def whole(self, *entries):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "w") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
        return [(e["role"], e["kind"], e["text"], e.get("status")) for e in transcript.whole(path)]

    ASK = {"questions": [{"question": "Which one?", "header": "Pick", "options": [{"label": "A"}, {"label": "B"}]},
                         {"question": "And then?", "options": []}]}

    def test_from_the_first_line_past_a_long_request_and_many_steps(self):
        steps = []
        for i in range(transcript.RECENT + 10):
            steps += [call(f"s{i}", "Read", file_path=f"f{i}"), result(f"s{i}")]
        shown = self.whole(user("Start"), {"type": "api-request-blob", "blob": "x" * (transcript.RECENT_TAIL + 10)},
                           *steps, claude({"type": "text", "text": "Done."}))
        self.assertEqual(shown[0], ("user", "text", "Start", None))
        self.assertEqual(shown[-1], ("assistant", "text", "Done.", None))
        self.assertEqual(len(shown), transcript.RECENT + 12)

    def test_a_question_and_its_answers(self):
        answered = dict(result("q", 'Your questions have been answered: "Which one?"="B", "And then?"="stop".'),
                        toolUseResult={"answers": {"Which one?": "B", "And then?": "stop"},
                                       "annotations": {"Which one?": {"notes": "the blue one"}}})
        self.assertEqual(self.whole(call("q", "AskUserQuestion", **self.ASK), answered), [
            ("assistant", "text", "**Pick**: Which one?\n\n- A\n- B\n\nAnd then?", None),
            ("user", "text", "Which one? → B (the blue one)\nAnd then? → stop", None)])

    def test_an_answer_only_in_the_results_text(self):
        self.assertEqual(self.whole(call("q", "AskUserQuestion", questions=self.ASK["questions"][:1]),
                                    result("q", 'Your questions have been answered: "Which one?"="A". You can now '
                                                'continue with these answers in mind.'))[-1],
                         ("user", "text", "A", None))

    def test_a_question_said_no_to_and_one_still_waiting(self):
        self.assertEqual(self.whole(
            call("q", "AskUserQuestion", **self.ASK),
            result("q", "The user doesn't want to proceed with this tool use.", True),
            user("Do it the other way"),
            call("w", "AskUserQuestion", **self.ASK),      # on Tasks' card with its buttons: not in the thread too
        ), [("assistant", "text", "**Pick**: Which one?\n\n- A\n- B\n\nAnd then?", None),
            ("assistant", "tool", "Question: not answered", "denied"),
            ("user", "text", "Do it the other way", None)])

    def test_a_question_answered_in_your_own_words(self):
        # Tasks' permit.py answers with a no that carries them (#3929): a card of several questions answered from the
        # message field, or what was written before the question came; they are yours in the thread, blank lines too
        for lead in ("The user answered on the task's page in their own words, not one choice per question:",
                     "Written to you while you worked, before your question showed (you haven't seen it yet):"):
            self.assertEqual(self.whole(
                call("q", "AskUserQuestion", **self.ASK),
                result("q", lead + "\n\nList them first.\n\nThen I pick.\n\nAsk again if it still stands.", True),
            )[-1], ("user", "text", "List them first.\n\nThen I pick.", None))

    def test_another_sessions_message_written_before_the_question(self):
        # A report that waited while Claude worked comes as the question's answer (permit.MEANWHILE, #3993): still its
        # card, with who sent it, and your own words beside it their own line
        head = "[From the session of task #3984 Tasks: links: answer it with tasks_message 3984.]"
        said = (f"Look at this too.\n\n{head}\n\nLanded in dev.\n\nAll done.\n\n"
                "[From Deck's project manager: answer it with tasks_pm_message Deck.]\n\nGo on.")
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "w") as f:
            for e in (call("q", "AskUserQuestion", **self.ASK),
                      result("q", "Written to you while you worked, before your question showed (you haven't seen it "
                             f"yet):\n\n{said}\n\nRead it first: ask again if your question still stands.", True)):
                f.write(json.dumps(e) + "\n")
        expected = [("Look at this too.", None),
                    ("Landed in dev.\n\nAll done.", {"kind": "task", "task": 3984, "title": "Tasks: links"}),
                    ("Go on.", {"kind": "pm", "project": "Deck"})]
        self.assertEqual([(e["text"], e.get("from")) for e in transcript.whole(path)][1:], expected)
        # The same words as a turn's prompt (turn.take_queue joins what waited) or read in mid-turn
        for entry in (user(said), queued(said)):
            with open(path, "w") as f:
                f.write("\n" + json.dumps(entry) + "\n")
            self.assertEqual([(e["text"], e.get("from")) for e in transcript.whole(path)], expected)

    def test_recent_still_shows_a_question_as_a_step(self):
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        with os.fdopen(fd, "w") as f:
            f.write("\n" + json.dumps(call("q", "AskUserQuestion", **self.ASK)) + "\n")
        self.assertEqual([e["kind"] for e in transcript.recent(path, "/nowhere", time.time())], ["tool"])

    def test_asking_shows_a_question_and_its_answer_in_the_recent_tail(self):
        # The PM pane's thread (#3896): its answer is your line, which the window's outbox waits for
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        steps = []
        for i in range(transcript.RECENT + 10):
            steps += [call(f"s{i}", "Read", file_path=f"f{i}"), result(f"s{i}")]
        answered = dict(result("q", 'Your questions have been answered: "Which one?"="B".'),
                        toolUseResult={"answers": {"Which one?": "B"}})
        with os.fdopen(fd, "w") as f:
            for e in [user("Start"), *steps, call("q", "AskUserQuestion", questions=self.ASK["questions"][:1]),
                      answered, claude({"type": "text", "text": "Done."})]:
                f.write(json.dumps(e) + "\n")
        shown = [(e["role"], e["kind"], e["text"]) for e in transcript.asking(path)]
        self.assertEqual(len(shown), transcript.RECENT)
        self.assertEqual(shown[-3:], [("assistant", "text", "**Pick**: Which one?\n\n- A\n- B"),
                                      ("user", "text", "B"), ("assistant", "text", "Done.")])

    def test_asking_reads_past_pictures_that_fill_the_tail(self):
        # Two pictures pasted to the PM and read by it (#3986): each Read's result carries the image as base64, a
        # line of a megabyte or so, and a tail filled with them left only the last steps in the pane, its earlier
        # messages gone while its question waited
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        self.addCleanup(os.remove, path)
        image = [{"type": "image", "source": {"type": "base64", "data": "A" * (transcript.RECENT_TAIL // 2 + 10)}}]
        with os.fdopen(fd, "w") as f:
            for e in [user("Where are we?"), claude({"type": "text", "text": "Two run."}),
                      user("These two\n\n[Image: /tmp/a.png]\n\n[Image: /tmp/b.png]"),
                      call("a", "Read", file_path="/tmp/a.png"), result("a", image),
                      call("b", "Read", file_path="/tmp/b.png"), result("b", image),
                      call("q", "AskUserQuestion", **self.ASK)]:
                f.write(json.dumps(e) + "\n")
        shown = [(e["role"], e["kind"], e["text"], e.get("status")) for e in transcript.asking(path)]
        self.assertEqual(shown, [("user", "text", "Where are we?", None), ("assistant", "text", "Two run.", None),
                                 ("user", "text", "These two\n\n[Image: /tmp/a.png]\n\n[Image: /tmp/b.png]", None),
                                 ("assistant", "tool", "Read: /tmp/a.png", None),
                                 ("assistant", "tool", "Read: /tmp/b.png", None)])


if __name__ == "__main__":
    unittest.main()
