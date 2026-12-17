import QtQuick
import Quickshell

// The launcher's Sound › Dictation: what plays while you dictate (#3812: pause, lower, mute or keep; Enter picks one,
// hypr/scripts/dictate-media keeps it), and (#4168) which microphones dictation may use with the lid closed, when the
// computer's own hears nothing, and in what order. One row per kind (Companion app, Bluetooth headphones, display or
// webcam, USB microphone) with its switch and what is connected of it now; Enter turns it on or off, Ctrl+Up/Down moves
// it. hypr/scripts/dictate-mic keeps the choice (mics --json, on/off/toggle, move) and dictate follows it. Launcher.qml
// asks it like its other Levels files (levels, titles, parents, items, activate, footer, entered) and moveSelected.
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["dictation"]
    readonly property var titles: ({ dictation: "Sound › Dictation" })
    readonly property var parents: ({ dictation: "sound" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string bin: Quickshell.env("HOME") + "/.config/hypr/scripts/dictate-mic"
    readonly property var glyphs: ({ companion: "tablet-smartphone", bluetooth: "headphones", display: "monitor", usb: "mic" })

    readonly property string mediaBin: Quickshell.env("HOME") + "/.config/hypr/scripts/dictate-media"
    property var media: ({ mode: "", modes: [] })   // dictate-media --json
    readonly property var mediaGlyphs: ({ pause: "pause", lower: "volume-1", mute: "volume-x", keep: "play" })
    readonly property var mediaSubs: ({
        pause: "Deck and other players pause, and go on after if they were playing",
        lower: "This computer's sound drops to a tenth while you speak",
        mute: "This computer's sound is silent while you speak",
        keep: "Nothing changes: music may end up in the dictation" })

    property var order: []    // dictate-mic mics --json's order: [{ kind, name, on, connected }]
    property var first: null  // the microphone it would take now with the lid closed
    property string lid: ""

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        return cur.kind === "dictmic" ? "Enter: on/off  ·  Ctrl+Up/Down: order"
             : cur.kind === "dictmedia" && cur.key !== media.mode ? "Enter: use this" : ""
    }
    function opened() {}
    function entered(level) { if (level === "dictation") { stateProc.running = true; mediaProc.running = true } }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "dictation") return { all: rows().map(row) }
        return []
    }

    function activate(it) {
        if (it.kind === "dictmedia") {
            sel()
            media = { mode: it.key, modes: media.modes }   // at once on screen, then written
            change.run([mediaBin, "set", it.key])
            return true
        }
        if (it.kind !== "dictmic") return false
        sel()
        run(["toggle", it.key])
        return true
    }
    // Ctrl+Up/Down (empty search): the selected kind moves, the selection with it
    function moveSelected(dir) {
        const l = launcher
        if (l.level !== "dictation") return false
        const cur = l.results[l.selIndex]
        const i = cur && cur.kind === "dictmic" && l.query === "" ? order.findIndex(o => o.kind === cur.key) : -1
        if (i < 0 || i + dir < 0 || i + dir >= order.length) { l.shakeNow(); return true }
        // At once on screen, then written; the read after it says the same
        const to = l.selIndex + dir   // read before the rows are rebuilt, which moves the selection
        const o = order.slice(); const t = o[i]; o[i] = o[i + dir]; o[i + dir] = t
        order = o
        Qt.callLater(() => l.select(to))
        run(["move", cur.key, String(dir)])
        return true
    }
    function run(args) { change.run([bin].concat(args)) }

    function rows() {
        const r = [{ kind: "header", name: "While you dictate" }]
        media.modes.forEach(m => r.push({
            kind: "dictmedia", key: m.id, name: m.name, glyph: m.id === media.mode ? "check" : mediaGlyphs[m.id] || "music",
            sub: mediaSubs[m.id] || "", extra: "dictation music media playing pause lower volume mute " + m.id }))
        r.push({ kind: "header", name: "With the lid closed" })
        order.forEach((o, i) => r.push({
            kind: "dictmic", key: o.kind, name: (i + 1) + ".  " + o.name, glyph: glyphs[o.kind] || "mic", switchOn: o.on,
            summary: o.connected.length ? o.connected.join(", ") : "none now",
            extra: "dictation microphone lid closed " + o.kind }))
        r.push({ kind: "note", name: first ? "Now it would listen through " + first.label
                                           : "Now none would: dictation says so instead of recording silence" })
        r.push({ kind: "note", name: "The built-in mic hears nothing with the lid closed: the first of these that is there listens" })
        return r
    }

    Timer { interval: 2000; repeat: true; running: s.shown; onTriggered: stateProc.running = true }
    Sh {
        id: stateProc
        command: [s.bin, "mics", "--json"]
        onResult: text => {
            if (change.busy) return   // between two changes: the read after the last one says it
            let j
            try { j = JSON.parse(text) } catch (e) { return }
            if (JSON.stringify(j.order) === JSON.stringify(s.order) && JSON.stringify(j.first) === JSON.stringify(s.first)) return
            s.sel()
            s.order = j.order || []; s.first = j.first || null; s.lid = j.lid || ""
        }
    }
    Sh {
        id: mediaProc
        command: [s.mediaBin, "--json"]
        onResult: text => {
            if (change.busy) return
            let j
            try { j = JSON.parse(text) } catch (e) { return }
            if (JSON.stringify(j) === JSON.stringify(s.media)) return
            s.sel()
            s.media = j
        }
    }
    // One change at a time, in order: a quick second Ctrl+Up while the first is written isn't lost (#4755). Read back
    // once the last is written, so a read between them doesn't move a row back for a moment
    ShQueue {
        id: change
        onDone: if (!busy) { stateProc.reread(); mediaProc.reread() }
    }
}
