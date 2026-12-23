import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// Dictation: what plays while you dictate (hypr/scripts/dictate-media, #3812), and which microphones it may use with the
// lid closed, when the computer's own hears nothing, and in what order (hypr/scripts/dictate-mic, #4168)
Scope {
    id: s
    property bool active: false            // it shows: microphones come and go
    property var media: ({ mode: "", modes: [] })      // dictate-media --json
    property var order: []                 // dictate-mic mics --json's order: [{ kind, name, on, connected }]
    property var first: null               // the microphone it would take now with the lid closed
    signal changing()                      // something that shows is about to change

    readonly property string scripts: Quickshell.env("HOME") + "/.config/hypr/scripts"
    readonly property var glyphs: ({ companion: "tablet-smartphone", bluetooth: "headphones", display: "monitor", usb: "mic" })
    readonly property var mediaGlyphs: ({ pause: "pause", lower: "volume-1", mute: "volume-x", keep: "play" })
    readonly property var mediaSubs: ({
        pause: "Players pause, and go on after",
        lower: "This computer’s sound drops to a tenth",
        mute: "This computer’s sound is silent",
        keep: "Music may end up in the dictation" })

    function read() { micsProc.reread(); mediaProc.reread() }
    // At once on screen, then written
    function setMedia(mode) {
        changing()
        media = { mode: mode, modes: media.modes }
        write(["/dictate-media", "set", mode])
    }
    function setMic(kind, on) {
        changing()
        order = order.map(o => o.kind === kind ? Object.assign({}, o, { on: on }) : o)
        write(["/dictate-mic", on ? "on" : "off", kind])
    }
    // One place up (-1) or down; false at the ends
    function move(kind, dir) {
        const i = order.findIndex(o => o.kind === kind)
        if (i < 0 || i + dir < 0 || i + dir >= order.length) return false
        const o = order.slice()
        o[i] = o[i + dir]; o[i + dir] = order[i]
        changing()
        order = o
        write(["/dictate-mic", "move", kind, String(dir)])
        return true
    }

    // Each reads the whole file and writes it back, so under a lock: those left waiting as the window closes go on by
    // themselves, after the one that runs
    readonly property string lock: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/nightdrive-dictation-prefs.lock"
    function write(args) { change.run(Lasting.command(["flock", lock, scripts + args[0]].concat(args.slice(1))), args) }
    Component.onDestruction: {
        const left = change.queue.map(j => j.job)
        if (left.length) Quickshell.execDetached(["flock", lock, "bash", "-c",
            'd=$1; shift; while (($#)); do n=$1; shift; "$d${@:1:1}" "${@:2:n-1}"; shift "$n"; done', "_", scripts]
            .concat(...left.map(a => [String(a.length)].concat(a))))
    }

    function json(text) { try { return JSON.parse(text) } catch (e) { return null } }
    Timer { interval: 2000; repeat: true; running: s.active; onTriggered: micsProc.running = true }
    Sh {
        id: micsProc
        command: [s.scripts + "/dictate-mic", "mics", "--json"]
        onResult: text => {
            const j = change.busy ? null : s.json(text)     // between two changes: the read after the last one says it
            if (!j || JSON.stringify([j.order, j.first]) === JSON.stringify([s.order, s.first])) return
            s.changing()
            s.order = j.order || []; s.first = j.first || null
        }
    }
    Sh {
        id: mediaProc
        command: [s.scripts + "/dictate-media", "--json"]
        onResult: text => {
            const j = change.busy ? null : s.json(text)
            if (!j || JSON.stringify(j) === JSON.stringify(s.media)) return
            s.changing()
            s.media = j
        }
    }
    // One change at a time, in order: a quick second move while the first is written isn't lost (#4755). Read back
    // once the last is written, so a read between them doesn't move a row back for a moment
    ShQueue {
        id: change
        onDone: if (!busy) { micsProc.reread(); mediaProc.reread() }
    }
}
