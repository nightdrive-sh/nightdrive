.pragma library
.import "MapMath.js" as M
.import "Charge.js" as Charge
// The rules and the words of a stop suggested on the open route (#6062), the window's (SuggestStops.qml, SuggestTile.qml) and Companion's
// (web/mapssuggest.js, #6115): what is asked of lib/suggest.py, and what its answer tells. clock: a "18:30" in the region's way.

// How far on the way Earlier (-1) and Later (1) look from the open one, in seconds of driving
function shifted(place, seconds, d) {
    const step = Math.max(600, Math.min(2700, seconds * 0.12)), gap = Math.max(300, seconds * 0.03)
    return d < 0 ? { at: Math.max(0, place.at - step), before: place.at - gap } : { at: place.at + step, after: place.at + gap }
}

// Where the charger of a place of the route's is: a place of the user's own may be some way off the one it is charged at
function spot(p) { const c = p.charge && p.charge.lat !== undefined ? p.charge : p; return { lat: c.lat, lng: c.lng } }
// Where among the route's places a stop of a plan (lib/chargeplan.py) is that is on it already
function placeOf(stops, s) { return s.place - stops.filter(o => !o.old && o.place < s.place).length }
// The stops to charge at, as suggest.py's Trip takes them: the plan's, or without one (null) those on the route. there: Charge.arrive's of the way
function charges(stops, places, parts, there) {
    if (stops) return stops.map(s => ({ lat: s.lat, lng: s.lng, name: s.name, at: s.by.at, metres: s.metres, seconds: s.seconds, place: s.old ? placeOf(stops, s) : null, to: s.leave, kw: s.kw }))
    const out = []
    let at = 0, metres = 0
    places.forEach((p, i) => {
        if (i) { at += parts[i - 1].seconds; metres += parts[i - 1].metres }
        if (p.charge && there && there[i]) out.push(Object.assign({ name: p.name, at: at, metres: metres, seconds: there[i].seconds, place: i, to: p.charge.to, kw: p.charge.kw }, spot(p)))
    })
    return out
}
// What the route keeps of one
function bare(p) { const q = {}; for (const k of ["id", "name", "kind", "glyph", "lat", "lng", "address", "full", "brief", "cc", "zoom", "box"]) q[k] = p[k]; return q }

function until(p, clock) { return clock(p.until === "24:00" ? "00:00" : p.until) }
function hours(p, clock) {
    return p.open === null ? "Opening hours unknown" : p.always ? "Open 24 hours"
        : "Open when you get there" + (p.until ? ", until " + until(p, clock) : "") + (p.holiday ? ". Holiday hours may differ" : "")
}
function brief(p, clock) { return p.open === null ? "hours unknown" : p.always ? "open 24 hours" : p.until ? "until " + until(p, clock) : "open" }
function more(p) { return p.charge ? "No extra time" : (p.rough && p.more >= 30 ? "about " : "") + (p.more < 30 ? "No extra time" : Charge.more(Math.max(60, p.more))) }
function extra(p) { return p.charge || p.more < 30 ? "None" : (p.rough ? "~" : "") + Charge.more(Math.max(60, p.more)) }
// A row of Change
function note(p, clock) { return M.duration(p.arrive) + " · " + (p.kw !== undefined ? p.kw + " kW · " + Charge.free(p) : brief(p, clock)) }
function detail(p) { return p.charge ? "By the charger" : more(p) }
// Eaten while the car charges: said, as that is why it is suggested. kind: suggest.json's
function beside(p, kind, imperial) {
    return "Charging " + M.duration(p.charge.seconds) + " at " + p.charge.name + ", " + kind.one + " " + M.distance(p.charge.metres, imperial).replace(" ", "\u00a0") + " away"
}
function filled(p) { return "Charging " + p.had + " → " + p.to + " %, about " + M.duration(p.seconds) }
// A place taken with a stop: by its name, or where both have the same one (ABC), by what it is
function named(near, s) { return near.name === s.name ? "its " + (near.what || "other place") : near.name }
