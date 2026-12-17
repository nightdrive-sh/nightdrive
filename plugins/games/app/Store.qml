import QtQuick
import Quickshell
import Quickshell.Io

// The games, from the core's list (hypr/scripts/games list --all --json: .desktop games, what Steam has installed and
// every game you own there), and starting or installing one. Read when the window opens and every 5 s after while it is
// open, so a Steam download's progress moves and a game installed meanwhile shows up without a restart. The window's
// two views (#4453) are installed (what plays now, downloads too) and library (everything, the uninstalled dimmed).
Item {
    id: s
    readonly property string cmd: Quickshell.env("HOME") + "/.config/hypr/scripts/games"
    property var games: []        // [{ id, name, source, icon, installed, progress, state, running, cover, hero, path }]
    // state: installed | downloading | library (owned in Steam, not installed)
    readonly property var installed: games.filter(g => g.state !== "library")
    readonly property var library: games
    property bool loaded: false
    property string error: ""
    // running: it was open already and came forward (#3632); installing: Steam's install dialog opened for it (#4453)
    signal started(string name, bool running, bool installing)

    function refresh() { if (!listProc.running) listProc.running = true }
    // One start at a time: a second Enter (or A) while the first is still starting would otherwise queue another
    // run of the same command, and Quickshell starts it once the first has exited, so the game starts twice (#4805)
    readonly property bool launching: launchProc.running
    function launch(game) {
        if (!game || launchProc.running) return
        launchProc.command = [cmd, "launch", game.id, "--json"]
        launchProc.name = game.name
        launchProc.running = true
    }

    Process {
        id: listProc
        command: [s.cmd, "list", "--all", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const next = JSON.parse(text).games || []
                    // Only when something changed: a new array would rebuild the grid and lose its place
                    if (JSON.stringify(next) !== JSON.stringify(s.games)) s.games = next
                    s.error = ""
                } catch (e) { s.error = "Couldn't read the games list" }
                s.loaded = true
            }
        }
    }
    Process {
        id: launchProc
        property string name: ""
        stdout: StdioCollector { id: launchOut }
        stderr: StdioCollector { id: launchErr }
        onExited: code => {
            let out = {}
            try { out = JSON.parse(launchOut.text) || {} } catch (e) {}
            if (code === 0) s.started(name, out.running === true, out.installing === true)
            else s.error = launchErr.text.trim() || "Couldn't start " + name
        }
    }
    Timer { interval: 5000; repeat: true; running: true; onTriggered: s.refresh() }
    Component.onCompleted: refresh()
}
