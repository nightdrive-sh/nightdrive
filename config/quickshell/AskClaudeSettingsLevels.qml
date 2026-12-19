import QtQuick

// The launcher's Settings › Ask Claude (#4945): what a new conversation's start shows above the field, opened with ↑
// from the empty field (AskClaudeStart.qml, #5486): Try, suggestions of what Claude can do here, and Recent, your last
// requests (the heading stays); with both off, ↑ opens nothing;
// and whether the bottom bar's button says "Ask Claude" after its robot (SessionsAsk.qml).
// The choices are AskClaudePrefs.qml's and show at once. Launcher.qml asks this file like its other Levels files
// (levels, titles, parents, items, activate, footer, entered).
Item {
    id: a
    property var launcher: null

    readonly property var levels: ["askclaudeprefs"]
    readonly property var titles: ({ askclaudeprefs: "Settings › Ask Claude" })
    readonly property var parents: ({ askclaudeprefs: "settings" })

    readonly property string summary: [AskClaudePrefs.showTry ? "Try" : "", AskClaudePrefs.showRecent ? "Recent" : ""]
                                      .filter(s => s !== "").join(", ") || "field only"
    readonly property var parts: [
        { key: "try", name: "Try", glyph: "lightbulb", sub: "Suggestions of what Claude can do here, with ↑ in the empty field",
          extra: "suggestions ideas examples" },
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
