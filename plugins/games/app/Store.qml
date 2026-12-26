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
    property var games: []        // [{ id, name, source, icon, installed, progress, state, running, cover, hero, path, size?, played? }]
    // state: installed | downloading | library (owned in Steam, not installed)
    readonly property var installed: games.filter(g => g.state !== "library")
    // Steam's library couldn't be read (its files moved or changed, #5685): Library then says so instead of showing the
    // installed games as if they were all
    property string libraryError: ""
    // One failed read after a good one is let pass, the list kept: Steam may be writing the files just then
    property bool libraryFailed: false
    readonly property var library: libraryError ? [] : games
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

    // Steam's own settings of a game (launch options, Proton)
    signal opened(string name)
    function properties(game) {
        if (!game || propProc.running) return
        propProc.command = [cmd, "properties", game.id]
        propProc.name = game.name
        s.error = ""            // the same one twice is told twice
        propProc.running = true
    }
    Process {
        id: propProc
        property string name: ""
        stderr: StdioCollector { id: propErr }
        onExited: code => {
            if (code === 0) s.opened(name)
            else s.error = propErr.text.trim() || "Couldn't open " + name + "'s settings"
        }
    }

    // Steam's Big Picture (#5946): offered where Steam is. The command
    // closes this window itself, and says so when Steam has to start first
    property bool bigPicture: false
    function openBigPicture() {
        if (!bigPicture || bigProc.running) return
        s.error = ""
        bigProc.running = true
    }
    Process {
        id: bigProc
        command: [s.cmd, "big-picture"]
        stderr: StdioCollector { id: bigErr }
        onExited: code => { if (code !== 0) s.error = bigErr.text.trim() || "Couldn't open Big Picture" }
    }
    Process {
        running: true
        command: [s.cmd, "big-picture", "status", "--json"]
        stdout: StdioCollector { onStreamFinished: { try { s.bigPicture = JSON.parse(text).available === true } catch (e) {} } }
    }

    Process {
        id: listProc
        command: [s.cmd, "list", "--all", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const out = JSON.parse(text)
                    const next = out.games || []
                    const failed = !!out.library_error
                    const passing = failed && s.loaded && !s.libraryFailed && !s.libraryError
                    s.libraryFailed = failed
                    if (passing) return
                    s.libraryError = out.library_error || ""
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
