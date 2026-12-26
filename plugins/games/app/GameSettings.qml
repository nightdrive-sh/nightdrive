import QtQuick
import Quickshell.Io

// The picked game's own settings (#6044): its Proton, FPS cap, MangoHud and launch options, as `games settings` reads and
// writes them in Steam's files (hypr/scripts/games_settings.py). Read when its page opens; `now` is null until then, for a
// game that isn't Steam's, and where they can't be read (`problem` says why).
Item {
    id: s
    required property string cmd
    property string gameId: ""           // "" while no page is open
    property var now: null
    property string problem: ""
    readonly property bool busy: setProc.running
    signal failed(string why)

    onGameIdChanged: { now = null; problem = "" }
    // Read at each look, the same game's too: Steam may have changed them
    function look(id) { gameId = id; read() }
    function read() {
        if (!gameId || busy) return
        readProc.running = false        // the game before's, if it is still being read
        readProc.command = [cmd, "settings", gameId, "--json"]
        readProc.of = gameId
        readProc.running = true
    }
    // One at a time: a second press while the first is being written does nothing
    function set(args) {
        if (!now || busy) return
        setProc.command = [cmd, "settings", gameId].concat(args, ["--json"])
        setProc.of = gameId
        setProc.running = true
    }
    function take(text, of) {
        if (of !== gameId) return
        try { const got = JSON.parse(text); now = got.id === of ? got : null } catch (e) { now = null }
    }
    Process {
        id: readProc
        property string of: ""
        stdout: StdioCollector { id: readOut }
        stderr: StdioCollector { id: readErr }
        onExited: code => {
            if (code === 0) { s.take(readOut.text, of); if (of === s.gameId) s.problem = "" }
            else if (of === s.gameId) s.problem = readErr.text.trim()
        }
    }
    Process {
        id: setProc
        property string of: ""
        stdout: StdioCollector { id: setOut }
        stderr: StdioCollector { id: setErr }
        onExited: code => {
            if (code === 0) s.take(setOut.text, of)
            else s.failed(setErr.text.trim() || "Couldn't change the setting")
            if (code === 0 && s.now && s.now.problem) s.failed(s.now.problem)
            // As it is now, or another game's page opened meanwhile. Later, as this process still counts as running here
            if (code !== 0 || of !== s.gameId) Qt.callLater(s.read)
        }
    }
}
