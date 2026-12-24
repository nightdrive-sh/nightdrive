#!/usr/bin/env python3
"""Tailscale's menu (#5056, Wake #4832, Screens #5827): a click on a machine opens its row with its buttons (Terminal on
one's own online computer, Wake on an offline one `nightdrive wake` has learned), one row at a time; a row with nothing to do
doesn't open, and the copy button copies without opening. A double click's second press, after the rows moved, does
nothing. Screens, over the machines, has the computers whose screen can be shown and no other: a click runs
`nightdrive connect NAME --detach` once, with dots till the window opens, which closes the menu; on an open one it closes
the menu at once and brings that forward, and its ✕ ends it, the menu staying. Wake runs `nightdrive wake NAME` once, with its end in a notification even when the menu is closed meanwhile.
The real menu in Quickshell, offscreen, with stand-ins for tailscale, the terminal, nightdrive and notify-send.
Run: .github/ci/check.py --test plugins/tailscale/menu_test.py
(MENU_SHOTS=DIR MENU_FONTS=~/.local/share/fonts as well: the menu's pictures, with made-up machines)"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QS = HERE.parents[1] / "config/quickshell"

# What the menu is made of: not the whole shell, whose singletons need a screen to draw on
PARTS = ["Icons", "Theme", "LastState", "Sh", "WakeMachines", "ConnectScreens", "TailscaleState", "MenuPointer", "MenuPill", "MenuHeader", "MenuRow", "MenuRowButton", "MenuSection",
         "MenuNote", "MenuButton", "BusyDots", "LevelRing", "Toggle"]
# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed() }\n"


def peer(name, online=False, user=1, os_="linux", ip="0.1"):
    return {"DNSName": name + ".tail1234.ts.net.", "HostName": "os-" + name,   # shown by its MagicDNS name
            "TailscaleIPs": [f"100.64.{ip}"],
            "Online": online, "OS": os_, "UserID": user}


STATUS = {"BackendState": "Running", "Self": peer("laptop", True, ip="0.9"), "User": {"2": {"DisplayName": "Sam"}},
          "Peer": {"a": peer("server", True, ip="0.2"), "g": peer("studio", True, ip="0.8"), "h": peer("den", True, ip="0.10"), "b": peer("Desk-PC", ip="0.3"), "c": peer("workstation-upstairs", ip="103.104"),
                   "d": peer("far-nas", ip="0.5"), "e": peer("phone", os_="iOS", ip="0.6"), "f": peer("sams-pc", user=2, ip="0.7")}}


def learned(name, home=False, via=""):
    return {"name": name, "mac": "02:00:00:00:00:01", "home": home, "via": via}


# far-nas: learned, but neither on this network nor with a helper, so it can't be woken from here
MACHINES = [learned("server", True), learned("desk-pc", via="helper"), learned("workstation-upstairs.tail1234.ts.net", True),
            learned("far-nas"), learned("sams-pc", True)]

# `nightdrive connect --json`: studio runs Nightdrive's desktop; server is on and Linux, but a server
# den's screen has a window here already (#5059): its row has ✕. attic runs Nightdrive too but is off, mini is a Mac
CONNECT = {"machines": [{"name": "studio", "online": True, "connect": True, "desktop": True},
                        {"name": "den", "online": True, "connect": True, "desktop": True, "open": True},
                        {"name": "server", "online": True, "connect": True, "desktop": False},
                        {"name": "attic", "online": False, "connect": False, "desktop": True},
                        {"name": "mini", "online": True, "connect": False, "desktop": False, "os": "macOS"}]}

FAKES = {
    "bin/tailscale": '#!/bin/sh\ncat "$HOME/status.json"\n',
    "bin/wl-copy": "#!/bin/sh\n",
    ".config/hypr/scripts/terminal": '#!/bin/sh\necho "terminal $*" >> "$HOME/calls"\n',
    "bin/notify-send": '#!/bin/sh\nprintf "%s|" "$@" >> "$HOME/notes"; echo >> "$HOME/notes"\n',
    ".local/bin/nightdrive": """#!/bin/sh
[ "$2" = list ] && exec cat "$HOME/machines.json"
[ "$1 $2" = "connect --json" ] && exec cat "$HOME/connect.json"
echo "$*" >> "$HOME/calls"
sleep 1.5
case "$1 $2" in
  "connect studio") echo '{"name": "studio", "opened": true}'; exit ;;
  "connect den") echo '{"name": "den", "opened": true, "already": true}'; exit ;;
  "connect close") sed -i 's/, "open": true//' "$HOME/connect.json"; echo '{"closed": "den"}'; exit ;;
esac
case $2 in
  desk-pc) echo '{"name": "desk-pc", "sent": true, "awake": true, "already": false, "seconds": 42}' ;;
  *) echo "no route" >&2; echo '{"error": "no route"}'; exit 1 ;;
esac
""",
}

SHELL = '''import QtQuick
import QtTest
import Quickshell
FloatingWindow {
    id: w
    implicitWidth: 340; implicitHeight: 620
    property var out: ({})
    property int closes: 0
    Connections { target: menu.item; function onClose() { w.closes++ } }
    TestEvent { id: events }
    function walk(it, f) { f(it); for (const c of it.children) walk(c, f) }
    function peers() {
        const r = {}
        walk(menu.item, it => { if (it.wakeName !== undefined && it.mainRow) r[it.modelData.host] = it })
        return r
    }
    function screens() {
        const r = {}
        walk(menu.item, it => { if (it.screenName !== undefined && it.closeButton && it.visible) r[it.screenName] = it })
        return r
    }
    function screenState() {
        const r = {}, s = screens()
        for (const k in s) r[k] = { x: s[k].closeButton.visible, busy: s[k].mainRow.busy, clickable: s[k].mainRow.interactive,
                                    detail: s[k].mainRow.detail, stops: menuNavLabels(s[k]) }
        return r
    }
    function buttons(p) { const r = {}; walk(p, it => { if (it.actionId !== undefined && it.visible) r[it.actionId] = it }); return r }
    function state() {
        const r = {}, p = peers()
        for (const k in p) r[k] = { actions: p[k].actions.map(a => a.id), open: p[k].open, height: p[k].height,
                                    clickable: p[k].mainRow.interactive, shown: Object.keys(buttons(p[k])) }
        return r
    }
    // The keys' stops inside an item, as shell.qml's navRows finds them, by their labels
    function menuNavLabels(p) { const r = []; walk(p, it => { if (it !== p && typeof it.navActivate === "function" && it.navEnabled !== false && it.visible && it.label) r.push(it.label) }); return r }
    function opened() { const p = peers(); return Object.keys(p).filter(k => p[k].open) }
    // A mouse click at an item's middle, or at a point of the window (a double click's second press, after a move)
    function click(it) { const c = it.mapToItem(bg, it.width / 2, it.height / 2); clickAt(c.x, c.y); return c }
    // Clicks come with MenuPointer.pointerAway as a shot left it (true), as after a key: it doesn't let one past the wait
    function clickAt(x, y) { events.mouseClick(bg, x, y, Qt.LeftButton, Qt.NoModifier, -1) }
    function shot(name) {
        const dir = Quickshell.env("MENU_SHOTS")
        MenuPointer.pointerAway = true   // no row lit by the last click's pointer (offscreen sends no leave)
        if (dir) bg.grabToImage(r => r.saveToFile(dir + "/" + name + ".png"), Qt.size(bg.width * 2, bg.height * 2))
    }
    Rectangle {
        id: bg
        anchors.fill: parent
        color: Theme.bg
        Loader { id: menu; x: 14; y: 14; width: parent.width - 28; source: "file://%MENU%" }
    }
    property var steps: [
        () => { menu.item.offlineOpen = true; menu.item.openOwner = "Sam" },
        () => { out.start = state(); out.selfClickable = menu.item.children.some(c => c.label === "laptop" && c.interactive) },
        () => shot("closed"),
        () => { click(peers()["server"].mainRow) },
        () => { out.server = opened(); shot("online-open") },
        () => { click(peers()["Desk-PC"].mainRow) },
        () => { out.desk = opened(); out.deskShown = state()["Desk-PC"].shown; shot("offline-open") },
        () => { click(peers()["Desk-PC"].mainRow) },
        () => { out.closed = opened() },
        () => { click(peers()["phone"].mainRow) },   // nothing to do there: it doesn't open
        () => { out.phone = opened(); click(peers()["Desk-PC"].copyButton) },
        () => { out.copy = { copied: menu.item.copied, open: opened() }; menu.item.copied = ""; click(peers()["server"].mainRow) },
        () => {   // a double click on a row under an open one: the first press closes that and opens this, which moves up
            const c = click(peers()["workstation-upstairs"].mainRow)
            clickAt(c.x, c.y)
            out.double = { open: opened(), copied: menu.item.copied }
        },
        () => { out.double.calls = WakeMachines.waking; shot("long-name-open") },
        () => {   // Wake, double-clicked: one wake, and its dots in the button's place
            const b = buttons(peers()["workstation-upstairs"]).wake, at = b.mapToItem(bg, 0, 0)
            const c = click(b); clickAt(c.x, c.y)
            out.wake = { x: at.x }
        },
        () => { const b = buttons(peers()["workstation-upstairs"]).wake
                out.wake.after = b.mapToItem(bg, 0, 0).x; out.wake.busy = b.busy; out.wake.label = b.label; shot("waking") },
        () => {   // Enter on the row, then at once on its Wake: keys don't wait
            menu.item.settle()   // as right after a click
            peers()["Desk-PC"].mainRow.navActivate()
            out.keys = { open: opened() }
            buttons(peers()["Desk-PC"]).wake.navActivate()
        },
        () => { const back = menu.item.navEscape()
                out.keys.back = back && back.label; out.keys.after = opened(); out.keys.again = menu.item.navEscape() },
        () => {   // an open row that went away with its section: Esc closes the menu, not a row no one sees
            menu.item.toggleRow(peers()["workstation-upstairs"].key); menu.item.offlineOpen = false
        },
        () => { out.gone = menu.item.navEscape(); menu.item.offlineOpen = true },
        () => {
            out.screens = screenState()
            out.above = screens()["studio"].mapToItem(bg, 0, 0).y < peers()["server"].mapToItem(bg, 0, 0).y
            const c = click(screens()["studio"].mainRow); clickAt(c.x, c.y)   // double-clicked: one connect
        },
        () => { out.connecting = screenState()["studio"]; out.connecting.closes = w.closes; shot("connecting") },
        () => {}, () => {}, () => {},
        () => { out.connected = { busy: ConnectScreens.isConnecting("studio"), closes: w.closes }; w.closes = 0 },
        () => {   // open already: ✕, double-clicked, ends it once, dots meanwhile, and the menu stays
            out.kept = screens()["den"]
            const c = click(screens()["den"].closeButton); clickAt(c.x, c.y)
        },
        () => { out.closing = screenState()["den"]; shot("closing") },
        () => {}, () => {}, () => {},
        () => { out.ended = screenState()["den"]; out.ended.closes = w.closes
                out.kept = out.kept === screens()["den"]; shot("ended")
                screens()["den"].closeButton.navActivate() },   // Enter again on the ✕ that went: no second close   // the same row: the arrows stay on it
        () => {   // open again, from elsewhere: the menu closes at once, before the window comes forward
            ConnectScreens.machines = ConnectScreens.machines.map(x => x.name === "den" ? Object.assign({}, x, { open: true }) : x)
            screens()["den"].mainRow.navActivate()
            out.forward = w.closes; menu.active = false
        },
        () => { menu.active = true; w.closes = 0 },
        () => {   // connecting, started elsewhere: dots with its ✕, and Enter doesn't close the menu. A computer that came on
            // moves the rows: a click at once is dropped
            ConnectScreens.machines = ConnectScreens.machines.map(x => x.name === "den" ? Object.assign({}, x, { open: true, connecting: true }) : x)
                .concat([{ name: "aaa", online: true, connect: true, desktop: true }])
            click(screens()["aaa"].mainRow)
            screens()["den"].mainRow.navActivate()
            out.coming = screenState()["den"]; out.coming.closes = w.closes; out.moved = ConnectScreens.isConnecting("aaa")
            menu.active = false
        },
        () => { menu.active = true },
        () => {},
        () => { menu.item.toggleRow(peers()["server"].key) },
        () => { buttons(peers()["server"]).ssh.navActivate() },
        () => { menu.active = false },   // closed while it waits
        () => {}, () => {}, () => {}, () => {},
        () => { out.left = Object.keys(WakeMachines.waking).length },
    ]
    property int at: 0
    Timer {
        // Past a double click's time, so each step's clicks are taken as the user's next ones
        running: true; repeat: true; interval: 600
        onTriggered: {
            if (w.at === 0 && !(menu.item && menu.item.peers.length && WakeMachines.machines.length
                                && ConnectScreens.machines.length)) return
            if (w.at < w.steps.length) { w.steps[w.at++](); return }
            console.warn("RESULT " + JSON.stringify(w.out))
            running = false
            Qt.quit()
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Menu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            home, app = Path(tmp) / "home", Path(tmp) / "app"
            app.mkdir()
            for name in PARTS:
                (app / f"{name}.qml").symlink_to(QS / f"{name}.qml")
            (app / "qmldir").write_text("".join(line + "\n" for line in (QS / "qmldir").read_text().splitlines()
                                                if line.split()[-1:] and line.split()[-1].removesuffix(".qml") in PARTS))
            (app / "kit").mkdir()
            for f in (QS / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "prefs").mkdir()   # TailscaleState's own import, and what the parts it brings use
            for f in (QS / "prefs").iterdir():
                (app / "prefs" / f.name).symlink_to(f)
            (app / "kit/AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL.replace("%MENU%", str(HERE / "TailscaleMenu.qml")))
            for name, text in FAKES.items():
                p = home / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
                p.chmod(0o755)
            fonts = os.environ.get("MENU_FONTS")   # the picture's icons: the throwaway home has no icon font
            if fonts:
                (home / ".local/share").mkdir(parents=True, exist_ok=True)
                (home / ".local/share/fonts").symlink_to(fonts)
            (home / "status.json").write_text(json.dumps(STATUS))
            (home / "machines.json").write_text(json.dumps({"machines": MACHINES}))
            (home / "connect.json").write_text(json.dumps(CONNECT))
            env = dict(os.environ, HOME=str(home), PATH=f"{home}/bin:{os.environ['PATH']}",
                       QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            try:
                run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            except subprocess.TimeoutExpired as e:   # a QML error stops the steps: show it
                raise AssertionError("the menu didn't finish:\n" + (e.stderr or b"").decode(errors="replace")[-4000:]) from None
            read = lambda n: (home / n).read_text().splitlines() if (home / n).exists() else []
            cls.calls, cls.notes = read("calls"), read("notes")
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("the menu didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_each_machine_has_the_buttons_it_can_use(self):
        s = self.r["start"]
        self.assertEqual({k: v["actions"] for k, v in s.items()},
                         {"server": ["ssh"], "studio": ["ssh"], "den": ["ssh"], "Desk-PC": ["wake"], "workstation-upstairs": ["wake"], "far-nas": [],
                          "phone": [], "sams-pc": []}, s)
        self.assertEqual({k for k, v in s.items() if v["clickable"]}, {"server", "studio", "den", "Desk-PC", "workstation-upstairs"},
                         "a row with nothing to do isn't clickable")
        self.assertFalse(self.r["selfClickable"], "this machine has only its copy button")

    def test_the_menu_opens_with_every_row_closed(self):
        s = self.r["start"]
        self.assertEqual({(v["open"], v["height"], len(v["shown"])) for v in s.values()}, {(False, 34, 0)}, s)

    def test_a_click_opens_one_row_at_a_time(self):
        self.assertEqual(self.r["server"], ["server"])
        self.assertEqual(self.r["desk"], ["Desk-PC"], "opening another closes the first")
        self.assertEqual(self.r["deskShown"], ["wake"])
        self.assertEqual(self.r["closed"], [], "a second click closes it")
        self.assertEqual(self.r["phone"], [], "a row with nothing to do doesn't open")

    def test_copy_works_without_opening_the_row(self):
        self.assertEqual(self.r["copy"], {"copied": "100.64.0.3", "open": []})

    def test_a_double_clicks_second_press_after_a_move_does_nothing(self):
        d = self.r["double"]
        self.assertEqual((d["open"], d["copied"], d["calls"]), (["workstation-upstairs"], "", {}), d)

    def test_wake_double_clicked_wakes_once_with_dots_in_its_place(self):
        w = self.r["wake"]
        self.assertEqual((w["busy"], w["label"]), (True, ""), w)
        self.assertEqual(w["after"], w["x"], "the button stays where it was")

    def test_screens_has_each_computer_whose_screen_can_be_opened_and_no_other(self):
        row = {"busy": False, "clickable": True}
        self.assertEqual(self.r["screens"], {"studio": {**row, "x": False, "detail": "", "stops": ["studio"]},
                                             "den": {**row, "x": True, "detail": "open", "stops": ["den", "Close den's screen"]}})
        self.assertTrue(self.r["above"], "over the machines")

    def test_a_click_connects_once_with_dots_and_its_window_closes_the_menu(self):
        c = self.r["connecting"]
        self.assertEqual((c["busy"], c["clickable"], c["closes"]), (True, False, 0), c)
        self.assertEqual(self.r["connected"], {"busy": False, "closes": 1})

    def test_x_ends_an_open_one_and_the_menu_stays(self):
        c, e = self.r["closing"], self.r["ended"]
        self.assertEqual((c["busy"], c["x"], c["clickable"]), (True, False, False), c)
        self.assertEqual((e["busy"], e["x"], e["detail"], e["clickable"], e["closes"]), (False, False, "", True, 0), e)
        self.assertIs(self.r["kept"], True, "a read made the rows anew")

    def test_one_connecting_from_elsewhere_has_dots_and_its_x(self):
        c = self.r["coming"]
        self.assertEqual((c["busy"], c["x"], c["clickable"], c["closes"]), (True, True, False, 0), c)

    def test_a_click_as_the_rows_move_does_nothing(self):
        self.assertIs(self.r["moved"], False)

    def test_an_open_one_comes_forward_after_the_menu_closes(self):
        self.assertEqual(self.r["forward"], 1)

    def test_keys_press_and_esc_closes_the_row_first(self):
        k = self.r["keys"]
        self.assertEqual(k["open"], ["Desk-PC"])
        self.assertEqual((k["back"], k["after"], k["again"]), ("Desk-PC", [], False), k)
        self.assertIs(self.r["gone"], False, "a row out of sight isn't closed by Esc: the menu is")

    def test_the_presses_ran_once_each(self):
        self.assertEqual(sorted(self.calls), ["connect close den --json", "connect den --detach --json", "connect studio --detach --json", "terminal -- bash -c ssh \"$1\"; [ $? = 255 ] && read -rsn1 -p \"Press a key to close\" _ server",
                                              "wake desk-pc --json", "wake workstation-upstairs.tail1234.ts.net --json"])

    def test_its_end_is_told_with_the_menu_closed(self):
        self.assertEqual(self.r["left"], 0)
        self.assertEqual(sorted(self.notes),
                         ["-a|Tailscale|--|desk-pc is awake|It answered after 42 s|",
                          "-a|Tailscale|-u|critical|--|workstation-upstairs.tail1234.ts.net wasn't woken|no route|"])


if __name__ == "__main__":
    unittest.main()
