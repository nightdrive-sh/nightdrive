import QtQuick
import qs.prefs

// Screen Mirroring in the launcher (AirPlay with doubletake; the mirroring plugin, plugins/mirroring): the AirPlay
// devices' rows under Settings › Other displays (DisplayLevels.qml asks for mirrorRows through Launcher.qml) and the
// pairing code's page, Screen Mirroring › Code. Launcher.qml asks it like its other Levels files (levels, titles, parents,
// items, activate, footer, entered) and enters it with Display's levels too. What it shows and
// does is prefs/MirrorPrefs.qml's, which Settings' Displays page uses too.
Item {
    id: s
    property var launcher: null

    readonly property var inputs: ["mirrorpin"]   // text fields: ⌘⇧V pastes into them (ClipPicker)
    readonly property var levels: ["mirrorpin"]
    readonly property var titles: ({ mirrorpin: "Screen Mirroring › Code" })
    readonly property var parents: ({ mirrorpin: "otherdisplays" })
    readonly property string level: launcher ? launcher.level : ""

    // A refresh rebuilds the rows: keep the selected one
    MirrorPrefs {
        id: mir
        active: s.launcher !== null && s.launcher.open && (s.level === "otherdisplays" || s.level === "mirrorpin")
        onChanging: if (s.launcher) s.launcher.keepSelection()
    }
    readonly property alias mirrorAvail: mir.there

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (level === "mirrorpin") return query !== "" ? "Enter: pair" : ""
        if (cur.kind === "mirrordev") return "Enter: " + (mir.mine(cur) ? "stop mirroring" : "mirror the screen here")
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "mirrorpin" || level === "display" || level === "otherdisplays") mir.read()
    }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "mirrorpin") return [{ kind: "mirrorcode", name: "Pair with " + (mir.name || "the receiver"), glyph: "key-round",
                                             summary: launcher.query === "" ? "type the code on the TV" : undefined, dimmed: launcher.query === "" }]
        return []
    }

    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "mirrordev") {
            if (mir.mine(it)) { mir.stop(); return true }
            // The share window can't be clicked under the launcher (it takes the keyboard): close it; a code request reopens it
            launcher.open = false
            mir.connect(it)
            return true
        }
        if (it.kind === "mirrorcode") {
            if (launcher.query === "") { launcher.shakeNow(); return true }
            mir.pair(launcher.query.trim())
            launcher.open = false           // the share window comes next
            return true
        }
        return false
    }

    // Rows for Settings › Other displays (DisplayLevels.qml). Nothing while the plugin isn't installed
    // or is off.
    function mirrorRows() {
        if (!mir.there) return []
        const r = [{ kind: "header", name: "Screen Mirroring" }]
        if (mir.devices.length === 0) r.push({ kind: "hint", name: "Looking for AirPlay devices…" })
        for (const d of mir.devices) {
            const on = mir.mine(d) && mir.state === "streaming"
            r.push({ kind: "mirrordev", name: d.name, ip: d.ip, extra: "airplay cast mirror " + d.model, glyph: mir.glyph(d),
                     summary: mir.says(d) || "AirPlay · mirror", trailGlyph: on ? "check" : undefined,
                     active: on })   // in use: Settings › Other displays' summary
        }
        return r
    }
}
