#!/usr/bin/env python3
"""Chat's place over a crash, a restart and the user's close (ChatKeep.qml, #5906; kit/placeapp.py runs it): a channel
that isn't the first one, read back in its lines, and a search of its messages. chatd is a stand-in that tells two
made-up channels and writes down what it is asked: no network. Coming back joins nothing and marks nothing read, though
lines came meanwhile; the user's first act does."""
import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

CHATD = """import json, os, sys, time
home = os.path.expanduser("~")
world = json.load(open(home + "/world.json"))
def tell(**e):
    print(json.dumps(e), flush=True)
tell(event="hello", networks={"net": {"name": "Net", "address": "hidden", "about": ""}}, suggested=[], nick="aurora")
time.sleep(0.5)
for name, c in world.items():
    tell(event="joined", network="net", channel=name)
    tell(event="history", network="net", target=name, lines=c["lines"], marker=c["marker"], more=False)
for line in sys.stdin:
    e = json.loads(line)
    with open(home + "/asked", "a") as f:
        f.write(line)
    if e["cmd"] == "search":
        hits = [m for m in reversed(world[e["target"]]["lines"]) if e["text"] in m["text"]]
        tell(event="found", network="net", target=e["target"], text=e["text"], lines=hits)
"""


def at(i):
    return f"2026-12-24T{10 + i // 60:02}:{i % 60:02}:00.000Z"


class Data(placeapp.Base):
    name = "chat"
    fields = """
            function read(): string {
                const l = conv.lines, v = (function find(i) { if (i.lines === undefined && i.contentY !== undefined && i.count !== undefined && i.model !== undefined) return i
                    for (const k of i.children) { const r = find(k); if (r) return r } return null })(conv)
                const top = v ? Math.max(0, v.indexAt(v.width / 2, v.contentY + 1)) : -1
                return JSON.stringify({ ready: keeper.live && store.picked !== "" && l.length > 0, picked: store.picked, view: store.view, at: panes.at, look: store.personLook, people: panes.peopleWanted,
                    top: l[top] ? l[top].text || "" : "", query: messageSearch.searchField.text, hits: messageSearch.hits.length, unread: chat.unread(store.picked) })
            }
            function go(): void { win.open("net/#two", true) }
            function up(): void { conv.scroll(-1); conv.scroll(-1); panes.peopleWanted = false }
            function lookFor(): void { win.searchMessages(); messageSearch.searchField.text = "7"; chat.searchMessages(store.picked, "7") }
            function act(): void { conv.acted() }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("chat")
        self.probe()
        backend = self.root / "plugins/chat/backend"
        backend.mkdir()
        (backend / "chatd.py").write_text(CHATD)
        self.home = self.root / "home"
        self.world(100)

    def world(self, count, names=("#one", "#two")):
        (self.home / "world.json").write_text(json.dumps({name: {"marker": at(99), "lines": [
            {"id": f"{name}{i}", "from": "uma" if i % 2 else "mika", "kind": "msg", "time": at(i), "text": f"line {i} in {name}"} for i in range(count)]}
            for name in names}))

    def asked(self):
        """What chatd has been asked to do, but for the window's focus told"""
        file = self.home / "asked"
        return [e for e in map(json.loads, file.read_text().splitlines()) if e["cmd"] != "focus"] if file.exists() else []

    def forget(self):
        (self.home / "asked").unlink(missing_ok=True)

    def there(self, now):
        return now.get("picked") == "net/#two" and now["ready"]


class Channel(Data, placeapp.Case):
    def went(self):
        super().went()
        self.still()
        self.ipc("up")
        now = self.still(1.2)           # the scroll is written a second after it (ReadingPlace)
        self.assertRegex(now["top"], r"line \d+ in #two")
        self.assertNotIn("line 99", now["top"])
        self.assertEqual((now["at"], now["people"]), ("main", False))
        return now

    def rest(self, now):
        return (now.get("picked"), now["view"], now["at"], now["people"]) == ("net/#two", "conv", "side", True)

    def test_what_came_meanwhile_stays_unread_until_the_user_acts(self):
        was = self.went()
        self.restart()
        self.world(110)
        self.forget()
        self.start()
        now = self.still(1.2)
        self.assertEqual((now["picked"], now["top"], now["unread"]), ("net/#two", was["top"], 10))
        self.assertEqual(self.asked(), [])
        self.ipc("act")
        self.assertTrue(until(lambda: self.read()["unread"] == 0), self.read())
        until(self.asked)       # the window has it read at once; chatd writes the request down in its own time (#6164)
        self.assertEqual([(e["cmd"], e["target"], e["time"]) for e in self.asked()], [("seen", "#two", at(109))])

    def test_the_demo_leaves_the_place(self):
        was = self.went()
        self.ipc("demo", "aurora", target="chat")
        self.assertTrue(until(lambda: self.read()["picked"] not in ("", "net/#two")), self.read())
        time.sleep(1.5)
        self.assertEqual(self.kept()["rest"], {"picked": "net/#two"})
        self.restart()
        self.back(was)

    def test_a_channel_left_meanwhile_leaves_the_first(self):
        self.went()
        self.restart()
        self.world(100, ("#one", "#three"))
        self.forget()
        self.start()
        self.assertEqual(self.still()["picked"], "net/#one")
        self.assertNotIn("join", [e["cmd"] for e in self.asked()])
        self.no_errors()

    def test_one_asked_for_as_chat_starts(self):
        """A notification's Open: that one, not the kept one"""
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: self.read()))
        self.ipc("conversation", "net", "#one", target="chat")
        self.assertTrue(until(lambda: self.read()["ready"] and self.read()["picked"] == "net/#one"), self.read())
        time.sleep(1)
        self.assertEqual(self.read()["picked"], "net/#one")


class Search(Data, placeapp.Round):
    def went(self):
        super().went()
        self.ipc("lookFor")
        self.assertTrue(until(lambda: self.read()["hits"] == 19), self.read())
        return self.still()

    def rest(self, now):
        return (now.get("picked"), now["view"], now["query"]) == ("net/#two", "conv", "")


if __name__ == "__main__":
    unittest.main()
