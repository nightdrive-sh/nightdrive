.pragma library
// The bottom bar's session times (SessionsBar.qml): when a chip shows how long its turn has run or it has waited, and
// when that time turns orange. Kept apart so sessions_time_test.py can check the thresholds under Node.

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
