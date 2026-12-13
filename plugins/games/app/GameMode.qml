import QtQuick
import Quickshell
import Quickshell.Io

// Game Mode for the window's switch (#4589): the CPU at full speed, as Launcher › Settings › Game Mode has it. The one
// state is power-profiles-daemon's, read through the core's script (hypr/scripts/game-mode): once at the start, and
// again when the signal bus says it changed (the state `gamemode`), so a change made in Settings, by a rule or by
// Claude shows here too. turn() asks as `--by games`, so a rule can tell who asked.
Item {
    id: g
    readonly property string cmd: Quickshell.env("HOME") + "/.config/hypr/scripts/game-mode"
    property bool available: false        // false: no performance profile here (no tuned-ppd), so no switch
    property bool on: false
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
        turnProc.command = ["setsid", "--fork", "--wait", cmd, on ? "off" : "on", "--by", "games"]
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
            g.on = s.state === "on"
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
        patterns: ["gamemode"]
        onReady: g.read()                 // what changed before the bus answered, or while it was away
        onMessage: msg => { if (msg.t === "gamemode") g.read() }
    }
    // Without the bus nothing tells of a change: look now and then instead
    Timer { interval: 5000; repeat: true; running: !bus.connected; onTriggered: g.read() }
    Component.onCompleted: read()
}
