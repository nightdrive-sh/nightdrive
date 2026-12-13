import QtQuick
import Quickshell
import Quickshell.Io

// Game Mode for the window's switch (#4589), as Launcher › Settings › Game Mode has it: the choice (mode: off, on while
// a game runs, or always) and whether it is on now (active). Both are the core's script's (hypr/scripts/game-mode), read
// at the start and again when the signal bus says one changed (gamemode.mode, gamemode), so a change made in Settings,
// by a rule or by Claude shows here too. The switch goes between off and while playing; what turns it on as a game
// starts is the shell's (quickshell/GameWatch.qml), as this window has closed by then. It asks as `--by games`, so a
// rule can tell who asked.
Item {
    id: g
    readonly property string cmd: Quickshell.env("HOME") + "/.config/hypr/scripts/game-mode"
    property bool available: false        // false: no performance profile here (no tuned-ppd), so no switch
    property string mode: "off"           // off | playing | always
    property bool active: false
    readonly property bool busy: turnProc.running      // a rule may hold the request, for a minute at most
    signal failed(string why)

    function read() {
        if (readProc.running) readProc.again = true    // it may have read the profile before this change
        else readProc.running = true
    }
    function toggle() {
        if (!available || busy) return
        // setsid --fork --wait: the answer comes here, but the window closing (a game starting) doesn't end a request
        // a rule still holds
        turnProc.command = ["setsid", "--fork", "--wait", cmd, mode === "off" ? "playing" : "off", "--by", "games"]
        turnProc.running = true
    }

    Process {
        id: readProc
        property bool again: false
        command: [g.cmd, "status", "--json"]
        stdout: StdioCollector { id: readOut }
        onExited: {
            let s = {}
            try { s = JSON.parse(readOut.text) || {} } catch (e) {}
            g.available = s.available === true
            g.mode = s.mode || "off"
            g.active = s.state === "on"
            if (again) { again = false; Qt.callLater(g.read) }
        }
    }
    Process {
        id: turnProc
        stderr: StdioCollector { id: turnErr }
        onExited: code => {
            if (code !== 0) g.failed(turnErr.text.trim() || "Couldn't change Game Mode")
            g.read()
        }
    }
    SignalSocket {
        id: bus
        patterns: ["gamemode", "gamemode.mode"]
        onReady: g.read()                 // what changed before the bus answered, or while it was away
        onMessage: msg => { if (msg.t === "gamemode" || msg.t === "gamemode.mode") g.read() }
    }
    // Without the bus nothing tells of a change: look now and then instead
    Timer { interval: 5000; repeat: true; running: !bus.connected; onTriggered: g.read() }
    Component.onCompleted: read()
}
