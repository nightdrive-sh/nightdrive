import QtQuick
import Quickshell
import qs.kit

// Times as the backup and the Hub write them, in words: "3 min ago", "yesterday 17:24". now moves on by whoever reads
Scope {
    id: t
    property date now: new Date()
    // "2026-12-12T22:43:38+0200" (Python's %z) or restic's "….128639261+02:00" as a Date: JavaScript wants the offset's
    // colon and at most milliseconds
    function parse(time) { return new Date(String(time).replace(/(\.\d{3})\d+/, "$1").replace(/([+-]\d\d)(\d\d)$/, "$1:$2")) }
    function day(d) {
        const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / 86400000)
        return days === 0 ? "today" : days === -1 ? "yesterday" : days === 1 ? "tomorrow"
             : Regional.format(d, d.getFullYear() === now.getFullYear() ? "day" : "short")
    }
    function when(time) {
        const d = parse(time)
        return isNaN(d) ? "" : day(d) + " " + Regional.format(d, "time")
    }
    function ago(time) {
        const d = parse(time)
        if (isNaN(d)) return ""
        const min = Math.floor((now - d) / 60000)
        if (min < 1) return "just now"
        if (min < 60) return min + " min ago"
        return (d.toDateString() === now.toDateString() ? "today" : Regional.format(d, "day")) + " " + Regional.format(d, "time")
    }
}
