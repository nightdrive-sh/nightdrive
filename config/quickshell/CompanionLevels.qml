import QtQuick
import qs.prefs

// The launcher's Settings › Companion: Companion on or off, and the address to open on the phone or tablet, copied with Enter. What it
// reads and does is prefs/CompanionPrefs.qml's, which the Settings window uses too. Launcher.qml asks it like its other
// Levels files (levels, titles, parents, items, activate, footer, entered). Modelled on TailscaleLevels.qml.
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["companion"]
    readonly property var titles: ({ companion: "Settings › Companion" })
    readonly property var parents: ({ companion: "settings" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string copied: launcher ? launcher.rowCopy.copied : ""   // a row just copied says so (RowCopy)
    readonly property string state: prefs.state         // the Settings row's
    CompanionPrefs { id: prefs; active: s.shown; onChanging: s.sel() }

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "systoggle") return "Enter: on/off"
        if (cur.kind === "compurl") return "Enter: copy the address"
        return ""
    }
    function opened() { prefs.read() }
    function entered(level) { if (level === "companion") { prefs.message = ""; prefs.read() } }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "companion") return { all: rows().map(row) }
        return []
    }

    function activate(it) {
        if (it.kind === "systoggle" && it.key === "companion") {
            sel()
            prefs.set(!prefs.on)
            return true
        }
        if (it.kind === "compurl") { launcher.rowCopy.copyText(it.copy); return true }
        return false
    }

    function rows() {
        const on = prefs.on, url = prefs.url
        const r = [{ kind: "systoggle", key: "companion", name: "Companion", glyph: "tablet-smartphone", switchOn: on }]
        if (prefs.message !== "") r.push({ kind: "hint", name: prefs.message })
        if (!prefs.tailscale) r.push({ kind: "hint", name: "Needs Tailscale, logged in: Settings › Tailscale" })
        if (on && url !== "") {
            r.push({ kind: "header", name: "On your phone or tablet" })
            r.push({ kind: "compurl", name: url, copy: url, glyph: "link", summary: copied === url ? "copied" : (prefs.running ? "" : "starting") })
        }
        // one line: off, what it is; on, what to do with the address
        r.push({ kind: "note", name: on ? prefs.openSaid : prefs.what })
        return r
    }
}
