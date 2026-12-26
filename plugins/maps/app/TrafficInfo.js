.pragma library
.import "MapMath.js" as M
// What the window and Companion's page have in common of the traffic's disturbances (lib/traffic.py's layer), and Chargers.qml of the
// charging points' sources: when more has to be asked for, what is wrong, and an item's words.

// The box a view of `w` x `h` px shows, [west, south, east, north]: all round the world where it goes over the date line, or is as wide
function box(v, w, h) {
    const b = M.box(v, w, h)
    return b[0] > b[2] || M.size(v.zoom) <= w ? [-180, b[1], 180, b[3]] : b
}
function meet(a, b) { return a[0] <= b[2] && b[0] <= a[2] && a[1] <= b[3] && b[1] <= a[3] }
// Whether a box has what the answer to another, `asked`, hasn't: a source's area not asked then, or for one asked by a box, more than its whole
// degrees
function beyond(known, asked, b) {
    return !known || known.sources.some(s => meet(b, s.area.box) && (!s.asked || !s.whole
        && (b[0] < Math.floor(asked[0]) || b[1] < Math.floor(asked[1]) || b[2] > Math.ceil(asked[2]) || b[3] > Math.ceil(asked[3]))))
}
function troubles(sources) { return sources.map(s => s.trouble).filter((t, i, all) => t && all.indexOf(t) === i).join(" ") }
// What is said where a view is all outside the areas there are, "" elsewhere
function abroad(known, v, w, h) {
    return known && known.covers && known.sources.every(s => M.outside(v, w, h, s.area.outline)) ? "Traffic information is shown only in " + known.covers : ""
}
// The items that still hold: `came` is when the answer came, ms. One that no newer has followed is good for half an hour
const OLD_MS = 1800000
function current(items, came, now) { return now - came > OLD_MS ? [] : items.filter(i => !i.end || i.end * 1000 > now) }
// Those whose area is in the box, of the ones asked: theirs is what shows, and the credit
function inBox(sources, b) { return sources.filter(s => s.asked && meet(b, s.area.box)) }

// When one began and ends (start and end in s since 1970, 0: not told). `form` is how the user has a day and a time of day written,
// { day(Date, whether with its year), time(Date) }: the window's and Companion's own

function midnight(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() }
// Days from now's to d's, by the calendar
function days(d, now) { return Math.round((midnight(d) - midnight(now)) / 86400000) }
function moment(s, now, form, last) {
    let d = new Date(s * 1000), dayOnly = d.getHours() + d.getMinutes() === 0
    if (dayOnly && last) d = new Date(s * 1000 - 60000)     // at midnight: the day before is the last one
    const off = days(d, now), day = form.day(d, d.getFullYear() !== now.getFullYear())
    if (dayOnly) return off === 0 ? "today" : day
    return off === 0 ? form.time(d) : Math.abs(off) === 1 ? day + " " + form.time(d) : day     // further off the time says little
}
function until(item, now, form) { return item.end ? "until " + moment(item.end, now, form, true) : "" }
function since(item, now, form) { return item.start ? "since " + moment(item.start, now, form, false) : "" }
// A row's: when it is over, or without that when it began
function brief(item, now, form) { return until(item, now, form) || since(item, now, form) }
function whole(item, now, form) {
    const both = [since(item, now, form), until(item, now, form) || "no end time given"].filter(t => t).join(", ")
    return both[0].toUpperCase() + both.slice(1)
}
// How much it hampers, where its source tells: nothing of a little
function severity(item) { return item.severity === "high" ? "Major disruption" : item.severity === "medium" ? "Some disruption" : "" }
