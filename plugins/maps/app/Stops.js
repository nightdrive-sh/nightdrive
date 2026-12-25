.pragma library
.import "MapMath.js" as M
// A route's places in their order: letters, their marks, and where a new one lengthens the way least.

function letter(i) { return String.fromCharCode(65 + i) }
function same(a, b) { return a.lat.toFixed(5) === b.lat.toFixed(5) && a.lng.toFixed(5) === b.lng.toFixed(5) }
// A place may be on the way more than once (there and back), but not twice in a row: that part would be of 0 km. One not picked
// yet (null) is no one's match
function apart(list) { return list.every((p, i) => !i || !p || !list[i - 1] || !same(p, list[i - 1])) }
// The list with one left of those that came to be twice in a row
function joined(list) { return list.filter((p, i) => !i || !p || !list[i - 1] || !same(p, list[i - 1])) }

// The places as the map marks them (web/marks.js): one mark for each, with all its letters. The last one's is the end's
function marks(places) {
    const out = []
    places.forEach((p, i) => {
        if (!p) return
        const there = out.find(m => same(m.place, p))
        if (there) there.letter += ", " + letter(i)
        else out.push({ place: p, letter: letter(i), end: i > 0 && i === places.length - 1 })
    })
    return out
}

// How far a point is from a piece of a line, in metres
function aside(p, a, b) {
    const ax = M.metres(p.lng, p.lat, a[0], p.lat) * Math.sign(M.wrap(a[0] - p.lng)), ay = M.metres(0, p.lat, 0, a[1]) * Math.sign(a[1] - p.lat)
    const bx = M.metres(p.lng, p.lat, b[0], p.lat) * Math.sign(M.wrap(b[0] - p.lng)), by = M.metres(0, p.lat, 0, b[1]) * Math.sign(b[1] - p.lat)
    const dx = bx - ax, dy = by - ay, long = dx * dx + dy * dy
    const t = long ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / long)) : 0
    return Math.hypot(ax + t * dx, ay + t * dy)
}

// Where among the stops (0: the first after the start) a new one goes. For each gap the lesser of two guesses at what it adds:
// there and back from the way that is known (`way`, a road seldom goes straight), and the detour as the crow flies. -1: it is
// beside itself in each
function best(places, p, way) {
    let least = Infinity, at = -1
    for (let i = 0; i < places.length - 1; i++) {
        const a = places[i], b = places[i + 1]
        if (same(a, p) || same(p, b)) continue
        let more = M.metres(a.lng, a.lat, p.lng, p.lat) + M.metres(p.lng, p.lat, b.lng, b.lat) - M.metres(a.lng, a.lat, b.lng, b.lat)
        if (way && way.parts && way.parts.length === places.length - 1) {
            const end = i + 1 < way.parts.length ? way.parts[i + 1].point : way.line.length
            for (let n = way.parts[i].point; n < end - 1; n++) more = Math.min(more, 2 * aside(p, way.line[n], way.line[n + 1]))
        }
        if (more < least - 1) { least = more; at = i }
    }
    return at
}

// The list with the one at `from` moved to `to`
function moved(list, from, to) {
    const out = list.slice()
    out.splice(to, 0, out.splice(from, 1)[0])
    return out
}
