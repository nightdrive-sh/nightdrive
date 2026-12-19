import QtQuick

// The launcher's Settings › Ask Claude (#4945): whether ↑ in the empty field shows Recent, your last requests, above it
// (AskClaudeStart.qml, #5486; Try's suggestions went in #5508); off, ↑ opens nothing;
// and whether the bottom bar's button says "Ask Claude" after its robot (SessionsAsk.qml).
// The choices are AskClaudePrefs.qml's and show at once. Launcher.qml asks this file like its other Levels files
// (levels, titles, parents, items, activate, footer, entered).
Item {
    id: a
    property var launcher: null

    readonly property var levels: ["askclaudeprefs"]
    readonly property var titles: ({ askclaudeprefs: "Settings › Ask Claude" })
    readonly property var parents: ({ askclaudeprefs: "settings" })

    readonly property string summary: AskClaudePrefs.showRecent ? "Recent" : "field only"
    readonly property var parts: [
        { key: "recent", name: "Recent", glyph: "history", sub: "Your last three requests, to open again, with ↑ in the empty field",
          extra: "recent requests questions history" },
        { key: "label", name: "Name in the bottom bar", glyph: "text-cursor", sub: "“Ask Claude” after its icon; off, the icon alone",
          extra: "label text icon only button bottom bar hide" }
    ]
    function rows() {
        return parts.map(p => ({ kind: "askpart", value: p.key, name: p.name, glyph: p.glyph, sub: p.sub, extra: p.extra,
                                 switchOn: AskClaudePrefs.shown(p.key) }))
    }

    function footer(level, query) { return level === "askclaudeprefs" ? "Enter: on/off" : "" }
    function opened() {}
    function entered(level) {}
    function items(level, q) {
        return level === "askclaudeprefs" ? { all: rows().map(t => ({ item: t, text: t.name, extra: t.extra })) } : []
    }
    function activate(it) {
        if (it.kind !== "askpart") return false
        launcher.keepSelection()
        AskClaudePrefs.setShown(it.value, !AskClaudePrefs.shown(it.value))
        return true
    }
}
