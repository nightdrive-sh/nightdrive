import Quickshell
import qs.kit
import "../kit/Dates.js" as Dates

// How dates and times are written, apart from the language, which stays (hypr/scripts/region, `nightdrive region set`:
// LC_TIME in ~/.config/locale.conf, so other programs follow it too). The kit's Regional watches that file and says which
// region is in use, so a change shows as soon as it is written.
Scope {
    id: p
    readonly property var keys: Object.keys(Regional.table).filter(k => k[0] !== "_")
    readonly property string current: Regional.key
    function nameOf(key) { return Regional.table[key].name }
    function localeOf(key) { return Regional.table[key].locale }
    // Today's date, a time and the week's first day, its way ("3.11.2026 · 14:30 · Mon")
    function sample(key) {
        const reg = Regional.table[key]
        const now = new Date(), t = new Date(now.getFullYear(), now.getMonth(), now.getDate(), 14, 30)
        return Dates.format(now, "short", reg) + "  ·  " + Dates.format(t, "time", reg) + "  ·  " + Dates.dayName(reg.weekStart, true)
    }
    function set(key) { Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/region", "set", key]) }
}
