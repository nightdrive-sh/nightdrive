.pragma library
// How much charge a drive leaves in the user's car: lib/car.py's arrive(), here for the window. car_test.py holds the two to the
// same answers. Also the words for it, and the list of cars searched (lib/cars.json).

// Seconds at a charger beside the charging itself, and how fast it goes: car.py's SETTLE, power, filling and between
var SETTLE = 300
function power(car, kw, percent) {
    if (car.plug === "type2") return Math.min(kw, car.ac || 11)
    const share = percent <= 50 ? 1 : percent <= 80 ? 1 - (percent - 50) / 60 : 0.25 - (percent - 80) / 100
    return Math.min(kw, (car.dc || car.usable * 1.5) * share)
}
function filling(car, kw) {
    const out = [0]
    for (let p = 0; p < 100; p++) out.push(out[p] + car.usable * 36 / power(car, kw, p + 0.5))
    return out
}
function between(table, start, end) {
    const at = v => { const i = Math.floor(v); return table[i] + (table[Math.min(100, i + 1)] - table[i]) * (v - i) }
    return Math.max(0, at(end) - at(start))
}

// route: a way of Route's; car: Prefs.car; start and winter in per cent; charging: by place, null or { to, kw } (Route.charging)
function arrive(route, car, start, winter, charging) {
    const each = car.use * (1 + winter / 100) / car.usable / 1000
    const ends = route.parts.slice(1).map(p => p.step).concat([route.steps.length])
    const at = [start], there = [null], whole = v => v >= 0 ? Math.floor(v + 0.5) : null
    let left = start, gone = 0, out = null
    function come() {
        const stop = charging && at.length < ends.length ? charging[at.length] : null     // not where the route ends
        at.push(whole(left))
        there.push(null)
        if (!stop || out !== null) return
        const seconds = between(filling(car, stop.kw), left, stop.to)
        there[there.length - 1] = { to: Math.max(at[at.length - 1], stop.to), seconds: seconds ? Math.floor(seconds + SETTLE + 0.5) : 0 }
        left = Math.max(left, stop.to)
    }
    route.steps.forEach((s, i) => {
        while (i === ends[at.length - 1]) come()
        const takes = s.drive * each
        if (out === null && takes > left) out = Math.round(gone + s.metres * left / takes)
        left -= takes
        gone += s.metres
    })
    while (at.length < ends.length + 1) come()
    const told = { at: at, out: out }
    if (charging && charging.slice(1, ends.length).some(s => s)) { told.there = there; told.charging = there.reduce((sum, t) => sum + (t ? t.seconds : 0), 0) }
    return told
}
// Whether that keeps to the least charges the user wants, at the chargers and on arrival
function lasts(charge, atStop, atEnd) {
    const enough = (v, least) => v !== null && v >= least
    return enough(charge.at[charge.at.length - 1], atEnd) && charge.at.every((v, i) => !(charge.there && charge.there[i]) || enough(v, atStop))
}

// How a charging point is now, by its state (lib/chargers.py): in a row, in a sentence of its own, and its colour as the map has it.
// c: the window's look
var TAKEN = "#ebd05b"       // a yellow of its own: the theme's caution is nearly orange, which reads as a fault beside the green
function free(p) {
    return p.state === "unknown" ? "availability unknown" : p.state === "broken" ? "out of order"
        : p.free + "/" + p.total + (p.state === "taken" ? " · all taken now" : " free" + (p.kw_free && p.kw_free < p.kw ? " (" + p.kw_free + " kW)" : ""))
}
function said(p) {
    return p.state === "free" ? p.free + " of " + p.total + " free now" : p.state === "taken" ? (p.total > 1 ? "All taken now" : "Taken now") + ", may be free when you get there"
        : p.state === "broken" ? "Out of order" : p.state === "unknown" ? "Availability unknown" : ""
}
function tint(state, c) { return state === "free" ? c.ok : state === "taken" ? TAKEN : state === "broken" ? c.danger : c.dim }
// How much longer a trip takes with another charger
function more(seconds) { const min = Math.round(seconds / 60); return !min ? "same time" : (min > 0 ? "+" : "−") + Math.abs(min) + " min" }

// Metres as told of an estimate: whole tens of kilometres, or whole ones in the first hundred
function rough(metres) { const to = metres < 100000 ? 1000 : 10000; return Math.round(metres / to) * to }

// Under the least the user wants left, which is in the warning colour
function low(percent, least) { return percent === null || percent < least }

// A car's words, without the marks over letters: "Škoda" is found by skoda, "ë-C3" by e-c3
function plain(text) { return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase() }
function name(car) { return [car.make, car.model, car.variant].filter(t => t).join(" ") }
function years(car) { return car.from === car.to ? String(car.from) : car.from + "–" + (car.to || "") }

// Those with each of the words in them, a word's beginning: "kia ev9", "ev9 gt", "enyaq 85"
function find(cars, text) {
    const words = plain(text).split(/\s+/).filter(w => w)
    return cars.filter(car => {
        const own = plain(name(car)).split(/\s+/)
        return words.every(w => own.some(o => o.startsWith(w)))
    })
}

// What a car of the list fills in. Its consumption is what leaves the battery, as the car's own display has it: WLTP's kWh/100 km
// has the losses of charging in it too, and the battery divided by that would fall short of WLTP's own range
function use(car) { return Math.round(car.usable / car.range * 1000) / 10 }
function filled(car) { return { name: name(car), usable: car.usable, use: use(car), plug: car.plug, dc: car.dc || 0, ac: car.ac || 0 } }

// A number as written, with a comma or a point; NaN when it is none or out of its range
function number(text, least, most) {
    const t = text.trim().replace(",", ".")
    const v = /^\d+(\.\d+)?$/.test(t) ? Number(t) : NaN
    return v >= least && v <= most ? v : NaN
}

// Which step of a way its `out` (arrive) falls in, -1 for none
function outStep(route, out) {
    let gone = 0
    return out === null ? -1 : route.steps.findIndex(s => (gone += s.metres) >= out)
}
