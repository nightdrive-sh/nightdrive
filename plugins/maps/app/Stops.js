.pragma library
.import "MapMath.js" as M
// A route's places in their order: letters, and where a new one lengthens the way least.

function letter(i) { return String.fromCharCode(65 + i) }

// How far a point is from a piece of a line, in metres
function aside(p, a, b) {
    const ax = M.metres(p.lng, p.lat, a[0], p.lat) * Math.sign(M.wrap(a[0] - p.lng)), ay = M.metres(0, p.lat, 0, a[1]) * Math.sign(a[1] - p.lat)
    const bx = M.metres(p.lng, p.lat, b[0], p.lat) * Math.sign(M.wrap(b[0] - p.lng)), by = M.metres(0, p.lat, 0, b[1]) * Math.sign(b[1] - p.lat)
    const dx = bx - ax, dy = by - ay, long = dx * dx + dy * dy
    const t = long ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / long)) : 0
    return Math.hypot(ax + t * dx, ay + t * dy)
}

// Where among the stops (0: the first after the start) a new one goes. For each gap the lesser of two guesses at what it adds:
// there and back from the way that is known (`way`, a road seldom goes straight), and the detour as the crow flies
function best(places, p, way) {
    let least = Infinity, at = 0
    for (let i = 0; i < places.length - 1; i++) {
        const a = places[i], b = places[i + 1]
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
