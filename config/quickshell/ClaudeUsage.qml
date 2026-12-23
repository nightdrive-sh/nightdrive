import QtQuick
import qs.kit

// One Claude Code account's plan usage in the Claude menu (ClaudeMenu.qml): its section, then a meter for each window
// (5-hour session, week, per-model week) with when it resets. usage is one of
// topbar/scripts/claude-usage --all's: { account, plan, windows: [{ key, percent, resetsAt, model, runsOut }], error }.
Column {
    id: u
    width: parent ? parent.width : 300
    spacing: 10

    property var usage: null
    property bool loaded: false

    function label(w) {
        if (w.key === "session") return "5-hour session"
        if (w.key === "weekly") return "Weekly"
        return "Weekly · " + (w.model || "model")
    }
    // "resets in 1h 28m" (under 24 h) or "resets Wed 01:00"
    function resets(iso) {
        const t = new Date(Math.round(new Date(iso) / 60000) * 60000)   // the API's time jitters: 21:59:59.9 is 22:00
        if (isNaN(t)) return ""
        const d = Math.round((t - new Date()) / 1000)
        if (d <= 0) return "resetting now"
        if (d < 86400) {
            const h = Math.floor(d / 3600), mi = Math.floor(d % 3600 / 60)
            return "resets in " + (h > 0 ? h + "h " : "") + mi + "m"
        }
        return "resets " + Regional.dayName(t.getDay(), true) + " " + Regional.format(t, "time")   // the region's time: 1:00 AM in the US
    }
    // "runs out in 5h" (under 24 h) or "runs out Tue": when the weekly quota ends at this pace, before it resets
    // (runsOut: topbar/scripts/claude-forecast; absent when it lasts or there is too little history)
    function runsOut(iso) {
        const t = new Date(iso)
        if (!iso || isNaN(t)) return ""
        const d = Math.round((t - new Date()) / 1000)
        if (d < 86400) return "runs out in " + Math.max(1, Math.round(d / 3600)) + "h"
        return "runs out " + Regional.dayName(t.getDay(), true)
    }
    readonly property var windows: usage && usage.windows ? usage.windows : []

    MenuSection { apart: true; title: "Usage" }

    MenuNote {
        visible: u.loaded && (u.windows.length === 0 || !!(u.usage && u.usage.error))
        text: u.usage && u.usage.error ? u.usage.error
            : "No usage data. Sign in to Claude Code (run claude) first."
    }

    Repeater {
        model: u.windows
        delegate: MenuMeter {
            required property var modelData
            readonly property color alarm: modelData.percent > 95 ? Theme.danger : modelData.percent > 90 ? Theme.warning : "transparent"
            width: u.width
            label: u.label(modelData)
            value: modelData.percent + "%"
            frac: modelData.percent / 100
            color: alarm.a > 0 ? alarm : Theme.accent
            valueColor: alarm.a > 0 ? alarm : Theme.text
            note: [u.resets(modelData.resetsAt), u.runsOut(modelData.runsOut)].filter(t => t).join(" · ")
        }
    }
}
