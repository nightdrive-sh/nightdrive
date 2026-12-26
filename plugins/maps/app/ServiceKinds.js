.pragma library
// Which kinds of service (lib/kinds.json) the empty search shows first: about two rows of them, the rest behind More….
// The window's (KindChips.qml) and Companion's (web/mapskinds.js, which gets this file as it is).

// Before there is any use, and between those picked as often
var USUAL = ["restaurant", "cafe", "grocery", "parking", "fuel", "pharmacy", "charging", "hotel", "atm", "toilets"]
var ROWS = 2

// The ids by how often each has been picked here (used: { id: times }), the most first. car: an electric one is chosen in
// Maps, and the charging points are then first until something is picked more, and never further than second
function order(ids, used, car) {
    const times = id => used && Number.isFinite(used[id]) ? used[id] : 0
    const place = id => car && id === "charging" ? -1 : USUAL.includes(id) ? USUAL.indexOf(id) : USUAL.length
    const all = ids.slice().sort((a, b) => times(b) - times(a) || place(a) - place(b))
    const at = all.indexOf("charging")
    if (car && at > 1) all.splice(1, 0, all.splice(at, 1)[0])
    return all
}

// How many of the buttons fit in ROWS rows with More… after them; all of them when they fit without it. widths: theirs in
// order, more: More…'s, wide: the rows', gap: between two
function fit(widths, more, wide, gap) {
    function rows(list) {
        let n = 1, x = 0
        for (const w of list) {
            if (x > 0 && x + gap + w > wide) { n++; x = 0 }
            x += (x > 0 ? gap : 0) + w
        }
        return n
    }
    if (rows(widths) <= ROWS) return widths.length
    let n = widths.length - 1
    while (n > 1 && rows(widths.slice(0, n).concat(more)) > ROWS) n--
    return n
}

// What is kept of the use, with one more of an id when given. Whatever else was in there is left out
function picked(used, id) {
    const out = {}
    for (const k of Object.keys(used || {})) if (Number.isFinite(used[k]) && used[k] > 0) out[k] = used[k]
    if (id) out[id] = (out[id] || 0) + 1
    return out
}
