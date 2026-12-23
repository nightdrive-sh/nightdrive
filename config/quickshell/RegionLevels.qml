import QtQuick
import qs.prefs

// The launcher's Settings › Region: how dates and times are written (3.11.2026 or 11/3/2026, 24 or 12 h, the week from
// Monday or Sunday), apart from the language, which stays. One row a region, each showing today its way. The choice is
// LC_TIME in ~/.config/locale.conf (prefs/RegionPrefs.qml, which Settings' Region page uses too): the rows' check moves
// as soon as it is written. Launcher.qml asks it like its other Levels files (levels, titles, parents, items, activate,
// footer, entered).
Item {
    id: r
    property var launcher: null

    readonly property var levels: ["region"]
    readonly property var titles: ({ region: "Settings › Region" })
    readonly property var parents: ({ region: "settings" })
    RegionPrefs { id: region }

    function footer(level, query) { return level === "region" ? "Enter: use it" : "" }
    function opened() {}
    function entered(level) {
        if (level === "region" && launcher) launcher.selectWhere(it => it.value === region.current)
    }
    function shiftActivate(it) {}

    function items(level, q) {
        if (level !== "region") return []
        const rows = region.keys.map(k => ({
            kind: "region", value: k, name: region.nameOf(k), glyph: k === region.current ? "check" : "calendar-clock",
            summary: region.sample(k), extra: region.localeOf(k) }))
        return { all: rows.concat([{ kind: "note", name: "Dates, times, the week's first day. The language stays" }])
                         .map(it => ({ item: it, text: it.kind === "note" ? "" : it.name, extra: it.extra || "" })) }
    }

    function activate(it) {
        if (it.kind !== "region") return false
        if (it.value === region.current) { launcher.shakeNow(); return true }
        launcher.keepSelection()
        region.set(it.value)
        return true
    }
}
