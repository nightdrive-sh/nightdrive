.pragma library
// Where on the map (web Mercator, as every web map): a view is { lng, lat, zoom }, the world 512 px wide at zoom 0, as
// MapLibre has it. The app's own moves are worked out here, so the view is known before the map has drawn it.

const WORLD = 512, EARTH = 40075016.686      // px at zoom 0; metres round the equator
const MAX_LAT = 85.051129, MIN_ZOOM = 1.5, MAX_ZOOM = 20

function size(zoom) { return WORLD * Math.pow(2, zoom) }
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)) }
function x(lng, zoom) { return (lng + 180) / 360 * size(zoom) }
function y(lat, zoom) {
    const s = Math.sin(clamp(lat, -MAX_LAT, MAX_LAT) * Math.PI / 180)
    return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * size(zoom)
}
function lat(py, zoom) {
    return clamp(Math.atan(Math.sinh(Math.PI * (1 - 2 * py / size(zoom)))) * 180 / Math.PI, -MAX_LAT, MAX_LAT)
}
// Only what is over the date line: a longitude taken through the sum comes out a hair off, and more at each start
function wrap(lng) { return lng >= -180 && lng <= 180 ? lng : ((lng + 180) % 360 + 360) % 360 - 180 }

// A view moved by pixels, right and down
function pan(v, dx, dy) {
    return { lng: wrap((x(v.lng, v.zoom) + dx) / size(v.zoom) * 360 - 180), lat: lat(y(v.lat, v.zoom) + dy, v.zoom), zoom: v.zoom }
}
function zoom(v, d) { return { lng: v.lng, lat: v.lat, zoom: clamp(v.zoom + d, MIN_ZOOM, MAX_ZOOM) } }

// A view read from a file or a command: whole and on the earth, else null
function valid(v) {
    if (!v || ![v.lng, v.lat, v.zoom].every(n => typeof n === "number" && isFinite(n))) return null
    return { lng: wrap(v.lng), lat: clamp(v.lat, -MAX_LAT, MAX_LAT), zoom: clamp(v.zoom, MIN_ZOOM, MAX_ZOOM) }
}
// The same place to the eye: within a pixel or so
function same(a, b) {
    return Math.abs(a.zoom - b.zoom) < 0.01 && Math.abs(x(a.lng, a.zoom) - x(b.lng, a.zoom)) < 2 && Math.abs(y(a.lat, a.zoom) - y(b.lat, a.zoom)) < 2
}

// How far a point is from a view's middle, in px right and down (the near way round the earth)
function offset(v, lng, lat) {
    return { x: wrap(lng - v.lng) / 360 * size(v.zoom), y: y(lat, v.zoom) - y(v.lat, v.zoom) }
}
// Whether all of a view of `w` x `h` px lies outside an area, its corners [[lng, lat] …]: no side of it comes into the view,
// and the view's middle isn't in it
function outside(v, w, h, area) {
    // The near way round the earth for the first corner, and the rest beside it: each its own way would tear the area in two
    const first = offset(v, area[0][0], area[0][1])
    const at = area.map(p => ({ x: first.x + (p[0] - area[0][0]) / 360 * size(v.zoom), y: y(p[1], v.zoom) - y(v.lat, v.zoom) }))
    let inside = false
    for (let i = 0; i < at.length; i++) {
        const a = at[i], b = at[(i + 1) % at.length], dx = b.x - a.x, dy = b.y - a.y
        // The part of the side that is in the view, from..to of its length
        let from = 0, to = 1
        for (const [d, lo, hi] of [[dx, -w / 2 - a.x, w / 2 - a.x], [dy, -h / 2 - a.y, h / 2 - a.y]]) {
            if (d === 0) { if (lo > 0 || hi < 0) to = -1; continue }
            from = Math.max(from, Math.min(lo / d, hi / d))
            to = Math.min(to, Math.max(lo / d, hi / d))
        }
        if (from <= to) return false
        if ((a.y > 0) !== (b.y > 0) && a.x - a.y * dx / dy > 0) inside = !inside
    }
    return !inside
}
// Metres between two points near one another
function metres(lngA, latA, lngB, latB) {
    const up = EARTH / 360
    return Math.hypot(wrap(lngB - lngA) * up * Math.cos(latA * Math.PI / 180), (latB - latA) * up)
}

// The view a found place { lng, lat, zoom, box } is looked at in, in `w` x `h` px: an area as a whole, but not further off
// than its kind says (France's box takes in half the world, for its islands), and what has no extent at least as close as now
function placeView(p, w, h, now) {
    let zoom = p.zoom || 16
    if (p.box) {
        const [west, south, east, north] = p.box
        const wide = Math.log2(w / (Math.max(1e-6, east - west) / 360 * WORLD)), high = Math.log2(h / Math.max(1e-6, y(south, 0) - y(north, 0)))
        zoom = clamp(Math.min(wide, high) - 0.2, zoom - 2, zoom + 2)
    } else if (now && now.zoom > zoom) zoom = now.zoom
    return valid({ lng: p.lng, lat: p.lat, zoom: zoom })
}

// The view a box [west, south, east, north] shows whole in, in `w` x `h` px
function boxView(box, w, h) {
    const [west, south, east, north] = box, top = y(north, 0), foot = y(south, 0)
    const wide = Math.log2(w / (Math.max(1e-6, east - west) / 360 * WORLD)), high = Math.log2(h / Math.max(1e-6, foot - top))
    return valid({ lng: (west + east) / 2, lat: lat((top + foot) / 2, 0), zoom: Math.min(wide, high, 17) })
}

// What a view of `w` x `h` px shows, [west, south, east, north]; over the date line west is the greater
function box(v, w, h) {
    const a = pan(v, -w / 2, h / 2), b = pan(v, w / 2, -h / 2)
    return [a.lng, a.lat, b.lng, b.lat]
}
// How many of the map's tiles of a level that takes
function tiles(v, w, h, level) {
    const n = size(level) / WORLD, at = size(v.zoom) / n
    const left = x(v.lng, v.zoom) - w / 2, top = y(v.lat, v.zoom) - h / 2
    return (Math.floor((left + w) / at) - Math.floor(left / at) + 1) * (Math.floor((top + h) / at) - Math.floor(top / at) + 1)
}
// Whether a view shows clearly more than one looked at before did, { lng, lat, zoom, wide, high (px) }:
// a fifth of it past an edge
function beyond(v, before, w, h) {
    const o = offset(v, before.lng, before.lat), part = Math.pow(2, v.zoom - before.zoom)
    return Math.abs(o.x) + w / 2 - part * before.wide / 2 > w / 5 || Math.abs(o.y) + h / 2 - part * before.high / 2 > h / 5
}

// A route's length and time in words
function distance(metres, imperial) {
    if (imperial) {
        const miles = metres / 1609.344
        return miles < 0.1 ? Math.round(metres / 0.3048 / 10) * 10 + " ft" : (miles < 99.95 ? miles.toFixed(1) : Math.round(miles)) + " mi"
    }
    return metres < 1000 ? Math.round(metres) + " m" : (metres < 99950 ? (metres / 1000).toFixed(1) : Math.round(metres / 1000)) + " km"
}
function duration(seconds) {
    const all = Math.max(1, Math.round(seconds / 60)), hours = Math.floor(all / 60)
    return hours ? hours + " h " + all % 60 + " min" : all + " min"
}

// How long ago, in words
function ago(seconds) {
    const n = (v, one) => v + " " + one + (v === 1 ? "" : "s") + " ago"
    if (seconds < 60) return "just now"
    if (seconds < 3600) return Math.floor(seconds / 60) + " min ago"
    return seconds < 86400 ? Math.floor(seconds / 3600) + " h ago" : n(Math.floor(seconds / 86400), "day")
}

// The scale bar: the longest round length (1, 2 or 5 and noughts) that fits in `most` px: { label, width }
function scale(v, most, imperial) {
    const metres = EARTH * Math.cos(v.lat * Math.PI / 180) / size(v.zoom)       // a pixel's
    let unit = imperial ? 0.3048 : 1, name = imperial ? "ft" : "m"
    const big = imperial ? 1609.344 : 1000
    if (metres * most >= big) { unit = big; name = imperial ? "mi" : "km" }
    const room = metres * most / unit, ten = Math.pow(10, Math.floor(Math.log10(room)))
    const n = (room >= 5 * ten ? 5 : room >= 2 * ten ? 2 : 1) * ten
    return { label: Number(n.toPrecision(1)) + " " + name, width: n * unit / metres }
}

// Where a time zone is, from the system's zone.tab ("FI	+6010+02458	Europe/Helsinki"): its city, for a first start.
// Nothing is asked of the net or of a location service for it
function zoneView(tab, zone) {
    for (const row of tab.split("\n")) {
        const [, at, name] = row.split("\t")
        if (name !== zone) continue
        const m = /^([+-])(\d\d)(\d\d)(\d\d)?([+-])(\d{3})(\d\d)(\d\d)?$/.exec(at)
        if (!m) return null
        const deg = (sign, d, min, s) => (sign === "-" ? -1 : 1) * (Number(d) + min / 60 + (s || 0) / 3600)
        return { lng: deg(m[5], m[6], m[7], m[8]), lat: deg(m[1], m[2], m[3], m[4]), zoom: 10 }
    }
    return null
}
