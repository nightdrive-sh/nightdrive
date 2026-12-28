import QtQuick
import Quickshell
import Quickshell.Io

// What Deck says it plays, from its state file ($XDG_RUNTIME_DIR/deck/state.json, written on every change and watched
// here), and the commands that change it (`deck ctl`): for the top bar's DeckMenu, the launcher's player row
// (MusicLevels) and Deck's window (app/Player.qml, a link to this file beside it). A pressed button looks pressed at
// once (optimistic) until Deck's state catches up. The playhead is reckoned from the state: Deck doesn't write it as it goes.
Item {
    id: d
    property bool active: true                  // false: nothing is read
    property int settleTime: 1200               // ms a pressed button's look waits for Deck's state to catch up
    property string deckBin: Quickshell.env("HOME") + "/.local/bin/deck"
    property string windowBin: Quickshell.env("HOME") + "/.local/bin/deck-window"

    property var info: null                     // title, artist, album, duration_ms, position_ms, playing, cover, liked, …; null = nothing plays
    property bool alive: false                  // a Deck is running (the file's pid lives)
    // What a Deck that doesn't answer yet waits for: "signin" (Spotify's, in the browser), "starting", or "" (#6189)
    property string waits: ""
    property bool known: false                  // looked once: before that, nothing is said of a Deck that isn't there
    property real updatedMs: 0
    property real nowMs: Date.now()
    property var optimistic: ({})               // { playing, liked } until Deck's state catches up
    readonly property bool playing: optimistic.playing !== undefined ? optimistic.playing : (info !== null && info.playing)
    readonly property var liked: optimistic.liked !== undefined ? optimistic.liked : (info ? info.liked : null)
    readonly property real duration: info ? info.duration_ms : 0
    readonly property real position: {
        if (!info) return 0
        let p = info.position_ms
        if (info.playing) p += nowMs - updatedMs
        return Math.max(0, Math.min(duration, p))
    }

    function ctl(args) { send(args) }           // the window's holds them while Deck starts (Player.qml)
    function send(args) {
        Quickshell.execDetached([deckBin, "ctl"].concat(args))
        settle.restart()
    }
    function togglePlay() {
        if (!info) return
        optimistic = Object.assign({}, optimistic, { playing: !playing })
        ctl(["toggle"])
    }
    function toggleLike() {
        if (liked === null || liked === undefined) return
        optimistic = Object.assign({}, optimistic, { liked: !liked })
        ctl(["like"])
    }
    function read() { file.reload() }
    // Spotify's sign-in page in the browser again
    function signIn() { Quickshell.execDetached([windowBin, "signin"]) }

    // The file as last read, and the pid it was found alive with. A Deck killed without cleaning up leaves its file
    // behind, so a pid not known yet is checked before its info shows: the player would flash by otherwise
    property var last: null
    property int alivePid: 0
    function take(j) {
        info = j.info
        updatedMs = j.updated_ms
        nowMs = Date.now()
    }
    function gone() { last = null; alivePid = 0; alive = false; info = null; waitCheck.running = true }
    function check() {
        if (pidCheck.running || !last) return
        pidCheck.pid = last.pid
        pidCheck.command = ["test", "-d", "/proc/" + last.pid]
        pidCheck.running = true
    }
    FileView {
        id: file
        path: d.active ? (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/deck/state.json" : ""
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            let j
            try { j = JSON.parse(text()) } catch (e) { d.gone(); return }
            d.last = j
            if (d.alive && j.pid === d.alivePid) d.take(j)
            d.check()
        }
        onLoadFailed: if (d.active) d.gone()
    }
    Process {
        id: pidCheck
        property int pid: 0
        onExited: code => {
            if (!d.last) return
            if (d.last.pid !== pid) { d.check(); return }   // another Deck started meanwhile
            if (code !== 0) { d.gone(); return }
            const known = d.alive && d.alivePid === pid
            d.alivePid = pid
            d.alive = true
            d.waits = ""
            d.known = true
            if (!known) d.take(d.last)
        }
    }
    Process {
        id: waitCheck
        command: [d.windowBin, "waits"]
        stdout: StdioCollector { id: waitOut }
        // Not onExited: a command that isn't there never exits, and the window would say nothing at all
        onRunningChanged: if (!running) { d.waits = d.alive ? "" : waitOut.text.trim(); d.known = true }
    }
    // A file that isn't there yet isn't watched, and a killed Deck changes nothing. Often while it starts, so the
    // controls come as soon as it answers
    Timer { interval: d.waits === "starting" ? 500 : 3000; repeat: true; running: d.active; onTriggered: file.reload() }
    Timer { interval: 250; repeat: true; running: d.active && d.playing; onTriggered: d.nowMs = Date.now() }
    Timer { id: settle; interval: d.settleTime; onTriggered: { d.optimistic = ({}); file.reload() } }
}
