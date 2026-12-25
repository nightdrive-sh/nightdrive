#!/usr/bin/env python3
"""Logs' place over a crash, a restart and the user's close (LogsKeep.qml, #5906; kit/placeapp.py runs it): a log of its
own, an entry in its middle open to its trace under a filter, and the list scrolled. The journal, the units and the
containers are stand-ins, never this machine's."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402

from placeapp import until  # noqa: E402

FOLLOW = '#!/bin/sh\ncase " $* " in *" -f "*) exec sleep 60;; esac\n'


class Data(placeapp.Base):
    name = "logs"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string {
                const v = list.view, s = store, r = s.index >= 0 && s.index < s.shown.count ? s.shown.get(s.index) : null
                return JSON.stringify({ ready: !s.loading && logsKeep.kept === null, source: s.source, level: s.level, words: s.words, field: list.filter.field.text,
                    rows: s.shown.count, following: s.following, entry: r ? r.message : "", open: !!r && r.open, top: v.count ? v.indexAt(100, v.contentY + 3) : -1,
                    end: v.atYEnd, own: nav.ownOpen, web: nav.webOpen, sidebar: keys.sidebarChoice })
            }
            function go(): void { """ + self.go + """ }
            function pick(): void { store.following = false; store.pick(150); store.toggle(150) }
            function top(): void { list.view.positionViewAtIndex(148, ListView.Beginning) }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("logs")
        self.probe()
        home = self.root / "home"
        bin_ = home / "bin"
        bin_.mkdir()
        for name, text in {"journalctl": FOLLOW, "systemctl": "#!/bin/sh\n", **dict.fromkeys(("docker", "podman", "ssh"), "#!/bin/sh\nexit 1\n")}.items():
            (bin_ / name).write_text(text)
            (bin_ / name).chmod(0o755)
        self.env.update(PATH=f"{bin_}:{self.env['PATH']}", XDG_CONFIG_HOME=str(home / ".config"))
        self.log_file = home / "one.log"
        self.log_file.write_text("".join(self.line(i) for i in range(400)))
        settings = home / ".config/nightdrive/logs.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"files": ["~/one.log"]}))

    def line(self, i):
        level = "ERROR" if i % 2 else "INFO"
        return f"2026-01-01 10:{i // 60:02}:{i % 60:02} {level} Entry {i} of it\n    at made_up.py:{i}\n    and more\n"

    def start(self):
        self.source = "file:" + str(self.log_file)
        super().start()


class Picked(Data, placeapp.Case):
    @property
    def go(self):
        return 'nav.ownOpen = false; keys.sidebarChoice = false; store.level = "error"; store.open("file:%s")' % (self.root / "home/one.log")

    def there(self, now):
        return now.get("source") == self.source and now["rows"] == 200

    def went(self):
        super().went()
        self.ipc("pick")
        self.ipc("top")
        now = self.still()
        self.assertEqual((now["entry"], now["open"], now["top"], now["following"]), ("ERROR Entry 301 of it", True, 148, False))
        return now

    def rest(self, now):
        return (now["source"], now["level"], now["entry"], now["following"], now["rows"], now["own"], now["sidebar"]) == (self.source, "debug", "", True, 400, False, False)

    def test_entries_written_meanwhile(self):
        was = self.went()
        self.restart()
        with open(self.log_file, "a") as f:
            f.write("".join(self.line(i) for i in range(400, 500)))
        self.start()
        now = self.still()
        self.assertEqual(now, {**was, "rows": 250})

    def test_an_entry_that_is_gone(self):
        self.went()
        self.restart()
        self.log_file.write_text("".join(self.line(i) for i in range(1000, 1100)))
        self.start()
        now = self.still()
        self.assertEqual((now["source"], now["level"], now["entry"], now["following"], now["end"]), (self.source, "error", "", True, True))

    def test_a_log_that_is_gone(self):
        self.went()
        self.restart()
        self.log_file.unlink()
        (self.root / "home/.config/nightdrive/logs.json").write_text('{"files": []}')
        self.start()
        self.assertTrue(until(lambda: self.read()["source"] == "journal:user"), self.read())

    def test_open_goes_over_it(self):
        """`logs open SOURCE` as it starts the window"""
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: "openSource" in self.shown() and self.ipc("openSource", "journal:system", "", target="logs") is not None))
        self.assertTrue(until(lambda: self.read().get("ready")), self.log())
        self.assertEqual(self.still()["source"], "journal:system")

    def shown(self):
        import subprocess
        return subprocess.run(["qs", "ipc", "-p", str(self.app), "show"], capture_output=True, text=True, env=self.env).stdout


class Following(Data, placeapp.Round):
    @property
    def go(self):
        return 'store.words = "entry 1"; list.filter.field.text = "entry 1"; store.open("file:%s")' % (self.root / "home/one.log")

    def there(self, now):
        return now.get("source") == self.source and now["rows"] == 111 and now["following"] and now["end"]

    def rest(self, now):
        return (now["source"], now["words"], now["field"], now["rows"]) == (self.source, "", "", 400)


if __name__ == "__main__":
    unittest.main()
