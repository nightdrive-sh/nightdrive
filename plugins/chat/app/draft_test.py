#!/usr/bin/env python3
"""What is written in Chat and not sent outlives its window (#5964, ChatDrafts.qml; kit/draftapp.py runs it): a text in
each of two conversations, back in both after a kill, a restart and the user's own close, with nothing sent, joined or
marked read by it. chatd is a stand-in that writes down what it is asked: no network.

    .github/ci/check.py --test plugins/chat/app/draft_test.py
"""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402
from draftapp import until  # noqa: E402

CHATD = """import json, os, sys, time
home = os.path.expanduser("~")
def tell(**e):
    print(json.dumps(e), flush=True)
def line(i):
    return {"id": "l%d" % i, "from": "uma", "kind": "msg", "time": "2026-12-24T10:%02d:00.000Z" % i, "text": "line %d" % i}
tell(event="hello", networks={"net": {"name": "Net", "address": "hidden", "about": ""}}, suggested=[], nick="aurora")
time.sleep(0.5)
for name in ("#one", "#two"):
    if not os.path.exists(home + "/left" + name):
        tell(event="joined", network="net", channel=name)
        tell(event="history", network="net", target=name, lines=[line(i) for i in range(9)], marker=line(4)["time"], more=False)
tell(event="conversation", network="net", nick="mika")
tell(event="nick", network="net", nick="aurora", wanted="aurora", taken=False, why="")
for raw in sys.stdin:
    with open(home + "/asked", "a") as f:
        f.write(raw)
"""


class ChatDraft(draftapp.Base):
    name = "chat"
    fields = """
            function read(): string { return JSON.stringify({ ready: store.picked !== "" && conv.lines.length > 0 || store.isPerson, picked: store.picked,
                rows: store.rows.map(r => r.id), text: conv.field.text, unread: chat.unread("net/#two") }) }
            function go(id: string): void { store.pick(id) }
            function type(text: string): void { conv.field.text = text }
            function send(): void { conv.field.send() }
            function talk(nick: string): void { chat.talkTo(nick, "net") }
            function leave(): void { win.leave() }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("chat")
        self.probe()
        backend = self.root / "plugins/chat/backend"
        backend.mkdir()
        (backend / "chatd.py").write_text(CHATD)
        self.home = self.root / "home"

    def asked(self):
        """What chatd has been asked, but for the window's focus told"""
        file = self.home / "asked"
        return [e for e in map(json.loads, file.read_text().splitlines()) if e["cmd"] != "focus"] if file.exists() else []

    def field(self, id_):
        """What the field has in that conversation"""
        self.assertTrue(until(lambda: id_ in self.read().get("rows", [])), f"{id_}: {self.read()}\n{self.log()}")
        self.ipc("go", id_)
        self.assertEqual(self.read()["picked"], id_)
        return self.read()["text"]

    def write(self, id_, text):
        self.field(id_)
        self.ipc("type", text)

    def closed(self, how):
        if how == "kill":
            self.kill()
            return
        if how == "restart":
            self.ipc("quit", target="leave")
        else:
            self.ipc("shut")
        self.proc.wait(10)

    def placed(self, id_):
        """The conversation open is on the disk too (AppPlace, on a second of its own): the next start opens there"""
        def there():
            try:
                return json.loads((self.home / "state/chat/place.json").read_text())["place"]["picked"] == id_
            except (OSError, ValueError, KeyError, TypeError):
                return False
        self.assertTrue(until(there), self.log())

    def two(self, how):
        """Written in a channel and to a person, the last one right before the end where the app has a say in it"""
        self.start()
        self.write("net/#two", "half an idea")
        self.write("net/mika", "two\nlines <b>as typed</b>")
        if how == "kill":
            self.on_disk("half an idea")
            self.on_disk("as typed")
            self.placed("net/mika")
        self.closed(how)
        (self.home / "asked").unlink(missing_ok=True)
        self.start()
        self.assertTrue(until(lambda: self.read()["text"]), self.log())         # the conversation it was closed in
        time.sleep(1.5)
        self.assertEqual((self.read()["picked"], self.read()["text"]), ("net/mika", "two\nlines <b>as typed</b>"))
        self.assertEqual((self.read()["unread"], self.asked()), (4, []), "nothing sent, joined or read by coming back")
        self.assertEqual(self.field("net/#two"), "half an idea")
        self.assertEqual(self.field("net/#one"), "")
        self.assertEqual(self.field("net/mika"), "two\nlines <b>as typed</b>")
        self.assertFalse([e for e in self.asked() if e["cmd"] != "seen"], "nor by a look at them")
        self.no_errors()

    def test_killed(self):
        self.two("kill")

    def test_restarted(self):
        self.two("restart")

    def test_closed_by_the_user(self):
        self.two("shut")

    def test_the_one_open_comes_back_unread(self):
        self.start()
        self.write("net/#two", "half an idea")
        self.on_disk("half an idea")
        self.placed("net/#two")
        self.kill()
        (self.home / "asked").unlink(missing_ok=True)
        self.start()
        self.assertTrue(until(lambda: self.read()["text"] == "half an idea"), self.log())
        time.sleep(1.5)
        self.assertEqual((self.read()["picked"], self.read()["unread"], self.asked()), ("net/#two", 4, []))

    def test_sent_or_emptied_is_off_the_disk(self):
        self.start()
        self.write("net/#one", "to be sent")
        self.write("net/#two", "to be emptied")
        self.on_disk("to be sent")
        self.on_disk("to be emptied")
        self.field("net/#one")
        self.ipc("send")
        self.assertTrue(until(lambda: [e["text"] for e in self.asked() if e["cmd"] == "send"] == ["to be sent"]))
        self.assertTrue(until(lambda: not any("to be sent" in d for d in self.disk())), self.disk())
        self.on_disk("to be emptied")
        self.write("net/#two", " ")
        self.nothing_left()
        self.kill()
        self.start()
        self.assertEqual([self.field(i) for i in ("net/#one", "net/#two")], ["", ""])

    def test_a_password_is_never_on_the_disk(self):
        self.start()
        self.write("net/#one", "/msg Nick")
        self.on_disk("/msg Nick")
        self.ipc("type", "/msg NickServ identify hunter2")
        self.nothing_left()
        self.write("net/#two", "an ordinary one")
        self.on_disk("an ordinary one")
        self.assertEqual(self.field("net/#one"), "/msg NickServ identify hunter2", "still in its field")
        self.closed("restart")
        # But for Quickshell's own log, which has what this test's probe tells (STATE); the rest of it has none
        kept = [p for p in self.home.rglob("*") if p.is_file() and b"hunter2" in p.read_bytes()
                and self.home / "quickshell" not in p.parents]
        self.assertEqual(kept, [])
        self.assertNotIn("hunter2", self.log())
        files = list((self.home / "state/nightdrive/drafts/chat").glob("*.json"))
        self.assertEqual([oct(f.stat().st_mode & 0o777) for f in files], ["0o600"])

    def test_someone_not_written_to_yet(self):
        """soju doesn't know of that conversation: it is opened again for its text"""
        self.start()
        self.ipc("talk", "lumi")
        self.write("net/lumi", "hi, are you")
        self.on_disk("hi, are you")
        self.kill()
        (self.home / "asked").unlink(missing_ok=True)
        self.start()
        self.assertEqual(self.field("net/lumi"), "hi, are you")
        self.assertEqual({e["cmd"] for e in self.asked()} - {"seen"}, {"talk"})

    def test_a_channel_left_keeps_its_text_until_it_is_open_again(self):
        self.start()
        self.write("net/#two", "for later")
        self.on_disk("for later")
        self.ipc("leave")
        (self.home / "left#two").touch()
        self.closed("shut")
        self.start()
        time.sleep(1.5)
        self.assertNotIn("net/#two", self.read()["rows"])
        self.on_disk("for later")
        self.assertNotIn("join", [e["cmd"] for e in self.asked()])
        self.closed("shut")
        (self.home / "left#two").unlink()
        self.start()
        self.assertEqual(self.field("net/#two"), "for later")

    def test_a_conversation_closed_stays_closed(self):
        self.start()
        self.ipc("talk", "lumi")
        self.write("net/lumi", "never mind")
        self.ipc("leave")
        self.on_disk("never mind")
        self.closed("shut")
        self.start()
        time.sleep(1.5)
        self.assertNotIn("net/lumi", self.read()["rows"])
        self.ipc("talk", "lumi")
        self.assertEqual(self.field("net/lumi"), "never mind")

    def test_the_demo_has_none_of_it(self):
        self.start()
        self.write("net/#two", "a real one")
        self.on_disk("a real one")
        self.ipc("demo", "aurora", target="chat")
        self.assertTrue(until(lambda: self.read()["picked"] not in ("", "net/#two")), self.read())
        self.assertEqual(self.read()["text"], "")
        self.ipc("type", "made up")
        time.sleep(1.5)
        self.assertFalse(any("made up" in d for d in self.disk()))
        self.on_disk("a real one")
        self.closed("restart")
        self.start()
        self.assertEqual(self.field("net/#two"), "a real one")

    def test_a_reload_has_the_last_keys(self):
        self.start()
        self.write("net/#two", "typed and reloaded")
        self.ipc("reload")
        self.assertTrue(until(lambda: self.after_reload().get("text") == "typed and reloaded"), self.log())
        self.on_disk("typed and reloaded")
        time.sleep(1.5)
        self.assertEqual(len(self.disk()), 1)
        self.no_errors()


if __name__ == "__main__":
    unittest.main()
