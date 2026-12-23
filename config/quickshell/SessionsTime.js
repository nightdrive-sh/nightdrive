.pragma library
// The bottom bar's session times (SessionsBar.qml): when a chip shows how long its turn has run or it has waited, and
// when that time turns orange; and whether you are away from it (Claude.qml). Kept apart so
// sessions_time_test.py can check the thresholds under Node.

// A shorter turn or wait shows no time: a quarter of an hour of work is still normal, and a time shown then only draws
// the eye (#5500; it was 5 min)
var TIME_AFTER = 1800
// A turn running longer is probably stuck: its time in the warning colour. An hour, twice TIME_AFTER: orange must come
// well after the time appears, or a time would be orange as soon as it shows (#5500; it was 10 min)
var STUCK_AFTER = 3600

// "35 min", "1 h 5 min"; "" before TIME_AFTER and when unknown (an old Claude Code without its record)
function age(since, now) {
    if (!since) return ""
    var t = Math.max(0, Math.floor(now - since))
    if (t < TIME_AFTER) return ""
    if (t < 3600) return Math.floor(t / 60) + " min"
    var m = Math.floor(t / 60) % 60
    return Math.floor(t / 3600) + " h" + (m ? " " + m + " min" : "")
}

// A working turn past STUCK_AFTER (one asking you isn't stuck: it waits for you)
function stuck(working, asking, since, now) {
    return !!working && !asking && since > 0 && now - since >= STUCK_AFTER
}

// Whether you are away: locked, or no input for `after` seconds. text: loginctl show-session's LockedHint, IdleHint and
// IdleSinceHint (µs; hypridle sets the hint IDLE_AFTER after the last input: hypridle.conf's first listener). Nothing
// from logind (a container): here. Companion's presence.py tells it the same way
var IDLE_AFTER = 60
function away(text, now, after) {
    var v = {}
    String(text).split("\n").forEach(function(l) { var i = l.indexOf("="); if (i > 0) v[l.slice(0, i)] = l.slice(i + 1).trim() })
    return v.LockedHint === "yes" || (v.IdleHint === "yes" && now - v.IdleSinceHint / 1e6 + IDLE_AFTER >= after)
}
