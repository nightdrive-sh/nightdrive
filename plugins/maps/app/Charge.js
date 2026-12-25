.pragma library
// How much charge a drive leaves in the user's car: lib/car.py's arrive(), here for the window. car_test.py holds the two to the
// same answers. Also the words for it, and the list of cars searched (lib/cars.json).

var LOW = 10        // per cent: under it the charge on arrival is in the warning colour

// route: a way of Route's; car: Prefs.car; start and winter in per cent
function arrive(route, car, start, winter) {
    const each = car.use * (1 + winter / 100) / car.usable / 1000
    const ends = route.parts.slice(1).map(p => p.step).concat([route.steps.length])
    const at = [start]
    let left = start, gone = 0, out = null
    route.steps.forEach((s, i) => {
        while (i === ends[at.length - 1]) at.push(left)
        const takes = s.drive * each
        if (out === null && takes > left) out = Math.round(gone + s.metres * left / takes)
        left -= takes
        gone += s.metres
    })
    while (at.length < ends.length + 1) at.push(left)
    return { at: at.map(v => v >= 0 ? Math.floor(v + 0.5) : null), out: out }
}

// Metres as told of an estimate: whole tens of kilometres, or whole ones in the first hundred
function rough(metres) { const to = metres < 100000 ? 1000 : 10000; return Math.round(metres / to) * to }

function low(percent) { return percent === null || percent < LOW }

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
