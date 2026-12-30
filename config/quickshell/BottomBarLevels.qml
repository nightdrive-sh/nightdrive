import QtQuick

// The launcher's Settings › Bottom bar (#4548): the bar on or off, its parts (Claude sessions, their +, Quick tasks,
// Ask Claude) and its sound. The choices are prefs/BottomBarPrefs.qml's (Settings' window has them too) and show at once. A part that can't
// show has no switch: its row says what is missing. The root search finds the bar's and the sound's rows too. Launcher.qml asks this
// file like its other Levels files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: b
    property var launcher: null

    readonly property var levels: ["bottombar"]
    readonly property var titles: ({ bottombar: "Settings › Bottom bar" })
    readonly property var parents: ({ bottombar: "settings" })
    readonly property QtObject prefs: BottomBar.prefs

    readonly property string summary: BottomBar.on ? "on" : "off"
    function partRow(p) {
        const why = prefs.missing[p.key]
        const row = { kind: "bottompart", value: p.key, name: p.name, glyph: p.glyph, sub: why || p.sub, extra: p.extra }
        return why ? Object.assign(row, { dimmed: true, missing: true })
                   : Object.assign(row, { switchOn: prefs.chosen(p.key), dimmed: !BottomBar.on || !prefs.usable(p.key), unusable: !prefs.usable(p.key) })
    }
    function rows() {
        const quiet = !BottomBar.sessions
        return [{ kind: "bottombar", name: "Show bottom bar", glyph: "panel-bottom", switchOn: BottomBar.on,
                  sub: prefs.about, extra: "sessions bar panel hide" }]
            .concat(prefs.parts.map(partRow),
                    [{ kind: "bottomsound", name: "Bottom bar sound", glyph: "volume-2", switchOn: prefs.sound !== "off", dimmed: quiet,
                       sub: prefs.soundAbout, extra: "sessions bar sound chime notification" }])
    }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (level !== "bottombar") return ""
        if (cur.unusable) return "Turn Claude sessions on first"
        return cur.missing ? "" : cur.kind === "bottomsound" ? "Enter: on/off  ·  Shift+Enter: listen" : "Enter: on/off"
    }
    // The sound is read on each opening too: the root search shows its row
    function opened() { prefs.readSound() }
    function entered(level) { if (level === "bottombar") { Claude.checkInstalled(); prefs.readSound() } }
    function shiftActivate(it) {
        if (it.kind === "bottomsound") prefs.listen()
    }
    function items(level, q) {
        return level === "bottombar" ? { all: rows().map(t => ({ item: t, text: t.name, extra: t.extra })) } : []
    }

    // Stays open: the bar behind the launcher shows the change
    function activate(it) {
        if (it.kind === "bottombar") { launcher.keepSelection(); prefs.setOn(!BottomBar.on); return true }
        if (it.kind === "bottompart") {
            if (it.missing || it.unusable) { launcher.shakeNow(); return true }
            launcher.keepSelection()
            prefs.setPart(it.value, !prefs.chosen(it.value))
            return true
        }
        if (it.kind === "bottomsound") {
            launcher.keepSelection()
            prefs.setSound(!it.switchOn)
            return true
        }
        return false
    }
}
