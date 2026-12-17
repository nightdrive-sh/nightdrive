import QtQuick
import Quickshell
import Quickshell.Io

// The songs to the Hub (#5328, songsync.py): once the songs have been left alone for a minute after a save (or a
// rename, a move to the trash), the folder's exports are brought up to date in the background, each changed song
// rendered by the engine's offline export and encoded to AAC, for Companion's Studio view. songsync.py decides what
// is exported, moved or removed; this only says when. Its first run, at the window's start, catches up on what changed
// while Studio was closed. A song saved less than a minute before quitting is exported by a run left behind (leave()).
// Off (the switch in your songs, ⌘O; by default on where a Hub is set up) the run takes this computer's songs away.
Item {
    id: sync
    required property string folder
    required property var prefs               // Studio's NdSettings: hubSync, true or false once set
    readonly property string script: decodeURIComponent(Qt.resolvedUrl("songsync.py").toString().replace(/^file:\/\//, ""))
    readonly property int quiet: 62000        // songsync.QUIET and a little: the song is due when the timer ends
    property bool hubSet: false
    // The switch: as set, else on where a Hub is set up
    readonly property bool on: typeof prefs.values.hubSync === "boolean" ? prefs.values.hubSync : hubSet
    property bool pending: false              // a save since the last run
    property string last: ""                  // the last run's answer, for checks over IPC
    property string error: ""                 // the last run's trouble (no ffmpeg, a failed render), shown by the switch

    function poke() { pending = true; timer.interval = quiet; timer.restart() }
    function now() { if (!run.running) { pending = false; run.running = true } else timer.restart() }
    // Turned: a run once the setting's file has it, which exports the songs or takes them away
    function setOn(value) { prefs.set({ hubSync: value }); pending = true; timer.interval = 1000; timer.restart() }
    // Quitting with a song saved since, or with a run going (it ends with the window): a run that outlives the window
    // takes over, waiting for the lock and out the minute itself
    function leave() {
        if (!(pending || run.running) || !folder) return
        Quickshell.execDetached(["setsid", "-f", "python3", "-I", script, "sync", "--wait", "--songs", folder])
        pending = false
    }

    Timer { id: timer; interval: sync.quiet; onTriggered: sync.now() }
    Timer { interval: 3000; running: sync.folder !== ""; onTriggered: sync.now() }   // the start's catch-up

    Process {
        id: run
        command: ["python3", "-I", sync.script, "sync", "--songs", sync.folder]
        onExited: code => { if (code !== 0) sync.error = "The sync stopped (" + code + "): see Studio's log" }
        stdout: StdioCollector {
            onStreamFinished: {
                sync.last = text.trim()
                let got = null
                try { got = JSON.parse(text) } catch (e) { return }
                sync.error = got.errors && got.errors.length ? got.errors[0] : ""
                if (sync.error) console.warn("Studio's Hub sync: " + got.errors.join("; "))
                // A song still being edited, or a run already going: come back when it is due
                if (typeof got.later === "number" || got.busy) { sync.pending = true; timer.interval = Math.max(5000, ((got.later || 30) + 2) * 1000); timer.restart() }
                else timer.interval = sync.quiet
            }
        }
    }
    Process {
        command: ["sh", "-c", "test -f \"${XDG_CONFIG_HOME:-$HOME/.config}/nightdrive/hub.json\""]
        running: true
        onExited: code => sync.hubSet = code === 0
    }
}
