.pragma library
// How Podcasts writes times: a place in an episode, a length, the day one came out

function clock(s) {
    s = Math.max(0, Math.round(s || 0))
    const two = n => String(n).padStart(2, "0"), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60
    return (h ? h + ":" + two(m) : m) + ":" + two(s % 60)
}
// "36 min", "1 h 5 min"
function length(s) {
    const m = Math.max(1, Math.round(s / 60))
    return m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "")
}
function count(n, word) { return n + " " + word + (n === 1 ? "" : "s") }
const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
// The day of a time (s since 1970) as of now (a Date), by calendar days; format(date, kind) is Regional's
function day(at, now, format) {
    if (!at) return "No date"
    const d = new Date(at * 1000), start = x => new Date(x.getFullYear(), x.getMonth(), x.getDate())
    const days = Math.round((start(now) - start(d)) / 86400000)
    return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? DAYS[d.getDay()]
         : format(d, d.getFullYear() === now.getFullYear() ? "day" : "short")
}
// How long an episode is, or what is left of it: at, where the player is when it is the one playing
function left(e, at, secs) {
    if (e.played && !(at > 0)) return "Played"
    return at > 0 && secs ? length(Math.max(0, secs - at)) + " left" : secs ? length(secs) : ""
}
