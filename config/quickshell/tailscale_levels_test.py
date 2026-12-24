#!/usr/bin/env python3
"""Tailscale's menu and the launcher's Settings › Tailscale have the machines from one place, TailscaleState (#5832): by
their MagicDNS names (not what their systems call themselves), other users' under their owner's. A read that finds
nothing new leaves the launcher's rows, one that does says so once before them, and a switch that fails says why. The
real level in Quickshell, offscreen, with a stand-in for tailscale.
Run: .github/ci/check.py --test config/quickshell/tailscale_levels_test.py"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"
ME, SAM = 12345678901234567, 12345678901234568   # past what a JS number holds: told apart only as strings


def peer(name, hostname, online=True, user=ME, os_="linux", ip="0.1"):
    return {"DNSName": name + ".tail1234.ts.net." if name else "", "HostName": hostname, "TailscaleIPs": [f"100.64.{ip}"],
            "Online": online, "OS": os_, "UserID": user}


def status(**more):
    return json.dumps({"BackendState": "Running", "Self": peer("laptop", "fedora", ip="0.9"),
                       "User": {str(SAM): {"DisplayName": "Sam"}},
                       "Peer": {"a": peer("phone", "localhost", os_="iOS", ip="0.2"), "b": peer("attic", "debian", False, ip="0.3"),
                                "c": peer("", "nameless", ip="0.4"), "d": peer("sams-pc", "win11", user=SAM, ip="0.5"), **more}})


FAKE = """#!/bin/sh
case "$1" in
  status) echo read >> "$HOME/calls"; cat "$HOME/status.json" ;;
  *) echo "$*" >> "$HOME/calls"; echo "access denied" >&2; exit 1 ;;
esac
"""

SHELL = '''import QtQuick
import Quickshell
FloatingWindow {
    id: w
    property var out: ({})
    property int kept: 0
    property int at: 0
    QtObject {
        id: fake
        property bool open: true
        property string level: "tailscale"
        property var rowCopy: ({ copied: "" })
        function keepSelection() { w.kept++ }
    }
    TailscaleLevels { id: lv; launcher: fake }
    function rows() { return lv.items("tailscale", "").all.map(r => [r.item.kind, r.item.name, r.item.ip || "", r.extra]) }
    property var steps: [
        () => { out.first = rows(); kept = 0 },
        () => {}, () => {},      // reads that find nothing new
        () => { out.same = kept
                Quickshell.execDetached(["sh", "-c", 'printf %s "$NEXT" > "$HOME/s"; mv "$HOME/s" "$HOME/status.json"']) },
        () => {}, () => {},
        () => { out.changed = kept; out.next = rows(); lv.activate({ kind: "systoggle", key: "tailscale" }) },
        () => { out.failed = rows().filter(r => r[0] === "hint").map(r => r[1]) ; fake.open = false },
        () => { console.warn("RESULT " + JSON.stringify(out)); Qt.quit() },
    ]
    Timer {
        running: true; repeat: true; interval: w.at === 0 ? 100 : 2000
        onTriggered: if (w.at > 0 || w.rows().length > 3) w.steps[w.at++]()
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class TailscaleLevel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app, home, run = (Path(tmp) / n for n in ("app", "home", "run"))
            (app / "kit").mkdir(parents=True)
            (app / "prefs").mkdir()
            (home / "bin").mkdir(parents=True)
            run.mkdir(mode=0o700)
            for d in (HERE, HERE / "kit", HERE / "prefs"):
                for f in d.iterdir():
                    if f.is_file() and f.suffix in (".qml", ".js", "") and f.name not in ("shell.qml", "AppImagePreview.qml"):
                        (app / f.relative_to(HERE)).symlink_to(f)
            (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL)
            (home / "bin/tailscale").write_text(FAKE)
            (home / "bin/tailscale").chmod(0o755)
            (home / "status.json").write_text(status())
            env = dict(os.environ, HOME=str(home), PATH=f"{home}/bin:{os.environ['PATH']}", XDG_RUNTIME_DIR=str(run),
                       NEXT=status(e=peer("studio", "studio", ip="0.6")), QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            try:
                p = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            except subprocess.TimeoutExpired as e:
                raise AssertionError("the level didn't finish:\n" + (e.stdout or b"").decode(errors="replace")[-4000:]) from None
            cls.calls = (home / "calls").read_text().splitlines()
        found = re.search(r"RESULT (\{.*\})", p.stdout + p.stderr)
        if not found:
            raise AssertionError("the level didn't run:\n" + (p.stdout + p.stderr)[-4000:])
        cls.r = json.loads(found.group(1))

    def test_machines_by_their_magicdns_names_and_other_users_under_theirs(self):
        self.assertEqual([r[1] for r in self.r["first"]],
                         ["Tailscale", "This machine", "laptop", "Online", "nameless", "phone", "Offline", "attic",
                          "Sam", "sams-pc", "More", "Admin console"])

    def test_a_machines_own_name_finds_it_too(self):
        self.assertIn("debian", next(r for r in self.r["first"] if r[1] == "attic")[3])

    def test_the_selection_is_kept_once_for_a_change_and_not_without_one(self):
        self.assertEqual((self.r["same"], self.r["changed"]), (0, 1))
        self.assertIn("studio", [r[1] for r in self.r["next"]])

    def test_a_failed_switch_says_why(self):
        self.assertEqual([c for c in self.calls if c != "read"], ["down"])
        self.assertEqual(self.r["failed"], ["Permission denied. Run once: sudo tailscale set --operator=$USER"])


if __name__ == "__main__":
    unittest.main()
