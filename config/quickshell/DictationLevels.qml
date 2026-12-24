import QtQuick
import qs.prefs

// The launcher's Sound › Dictation: what plays while you dictate (#3812: pause, lower, mute or keep; Enter picks one,
// hypr/scripts/dictate-media keeps it), and (#4168) which microphones dictation may use with the lid closed, when the
// computer's own hears nothing, and in what order. One row per kind (Companion app, Bluetooth headphones, display or
// webcam, USB microphone) with its switch and what is connected of it now; Enter turns it on or off, Ctrl+Up/Down moves
// it. prefs/DictationPrefs.qml reads and changes them, for Settings' Sound page too. Launcher.qml
// asks it like its other Levels files (levels, titles, parents, items, activate, footer, entered) and moveSelected.
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["dictation"]
    readonly property var titles: ({ dictation: "Sound › Dictation" })
    readonly property var parents: ({ dictation: "sound" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    DictationPrefs { id: dict; active: s.shown; onChanging: s.sel() }

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        return cur.kind === "dictmic" ? "Enter: on/off  ·  Ctrl+Up/Down: order"
             : cur.kind === "dictmedia" && cur.key !== dict.media.mode ? "Enter: use this" : ""
    }
    function opened() {}
    function entered(level) { if (level === "dictation") dict.read() }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "dictation") return { all: rows().map(row) }
        return []
    }

    function activate(it) {
        if (it.kind === "dictmedia") { dict.setMedia(it.key); return true }
        if (it.kind !== "dictmic") return false
        dict.setMic(it.key, !it.switchOn)
        return true
    }
    // Ctrl+Up/Down (empty search): the selected kind moves, the selection with it
    function moveSelected(dir) {
        const l = launcher
        if (l.level !== "dictation") return false
        const cur = l.results[l.selIndex]
        const to = l.selIndex + dir   // read before the rows are rebuilt, which moves the selection
        if (!cur || cur.kind !== "dictmic" || l.query !== "" || !dict.move(cur.key, dir)) { l.shakeNow(); return true }
        Qt.callLater(() => l.select(to))
        return true
    }

    function rows() {
        const r = [{ kind: "header", name: "While you dictate" }]
        dict.media.modes.forEach(m => r.push({
            kind: "dictmedia", key: m.id, name: m.name, glyph: m.id === dict.media.mode ? "check" : dict.mediaGlyphs[m.id] || "music",
            sub: dict.mediaSubs[m.id] || "", extra: "dictation music media playing pause lower volume mute " + m.id }))
        r.push({ kind: "header", name: "With the lid closed" })
        dict.order.forEach((o, i) => r.push({
            kind: "dictmic", key: o.kind, name: (i + 1) + ".  " + o.name, glyph: dict.glyphs[o.kind] || "mic", switchOn: o.on,
            summary: o.connected.length ? o.connected.join(", ") : "none now",
            extra: "dictation microphone lid closed " + o.kind }))
        r.push({ kind: "note", name: dict.first ? "Now it would listen through " + dict.first.label
                                           : "Now none would: dictation says so instead of recording silence" })
        r.push({ kind: "note", name: "The built-in mic hears nothing with the lid closed: the first of these that is there listens" })
        return r
    }
}
