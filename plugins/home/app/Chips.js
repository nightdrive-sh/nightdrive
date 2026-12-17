.pragma library
.import "Blocks.js" as Blocks
// What a chip under a page's title says of its entity (#5128): its icon, its value in a word or a number, and whether it
// needs a look. Pure functions over the states as the watch has them (lib/things.py); lib/chips.py says what a chip takes.

// Binary sensors whose "on" is something to look at. The rest (motion, a plug, a light) say how it is, no more
const CARES = ["door", "garage_door", "window", "opening", "lock", "moisture", "smoke", "gas", "carbon_monoxide", "safety", "tamper", "problem", "battery"]
const LOW_BATTERY = 15       // %: most batteries are a reading, not a warning of their own
// Covers that let someone in; a blind that is up, or an awning that is out, is as it should be
const DOORS = ["door", "garage", "gate", "window"]
const ALARM = { disarmed: "Disarmed", armed_home: "Armed home", armed_away: "Armed away", armed_night: "Armed night",
    armed_vacation: "Armed vacation", armed_custom_bypass: "Armed", pending: "Pending", arming: "Arming", disarming: "Disarming", triggered: "Alarm" }

// Whether it has nothing to say: not reached, or Home Assistant doesn't know
function silent(t) { return !t || !t.ok || t.state === "unknown" }

function cares(t) {
    if (silent(t)) return false
    if (t.domain === "lock") return t.state !== "locked"          // one on its way to locked isn't there yet
    if (t.domain === "cover") return t.state !== "closed" && (t.kind ? DOORS.indexOf(t.kind) >= 0 : !!t.careful)     // without a class its name tells
    if (t.domain === "binary_sensor") return !!t.on && CARES.indexOf(t.kind) >= 0
    if (t.domain === "sensor") return t.kind === "battery" && t.unit === "%" && t.value !== null && t.value <= LOW_BATTERY
    if (t.domain === "alarm_control_panel") return t.state === "triggered" || t.state === "pending"      // pending: it goes off unless disarmed
    return false
}

// A temperature's unit goes without saying: "21.4°"
function degrees(v) { return Blocks.num(v) + "°" }
function value(t) {
    if (silent(t)) return !t ? "…" : t.ok ? "Unknown" : "Unavailable"
    if (t.domain === "climate") return t.current !== null && t.current !== undefined ? degrees(t.current) : Blocks.word(t.state)
    if (t.domain === "sensor" && t.value !== null && t.value !== undefined && /^°[CF]$/.test(t.unit)) return degrees(t.value)
    if (t.domain === "sensor" || t.domain === "binary_sensor") return Blocks.reading(t)
    if (t.domain === "cover") return Blocks.coverWord(t)
    if (t.domain === "alarm_control_panel") return ALARM[t.state] || Blocks.word(t.state)
    return Blocks.word(t.state)
}

function glyph(t, domain) {
    if (domain === "alarm_control_panel") return cares(t) ? "siren" : silent(t) || t.state === "disarmed" ? "shield" : "shield-check"
    if (domain === "climate") return "thermometer"
    return Blocks.glyph(t, { lock: "lock", cover: "blinds" }[domain] || "activity")
}

// Whether this Home can show the chip (lib/chips.py's problem()); any other is a newer Home's, kept and shown as that
function known(domains, c) {
    return typeof c.entity === "string" && /^[a-z_]+\.[a-z0-9_]+$/.test(c.entity) && domains.indexOf(c.entity.split(".")[0]) >= 0
}

// Where chips of these widths go in a page `width` wide, in lines that are each centred: [{ x, y }], in order
function lines(widths, width, height, gap) {
    const out = []
    let line = [], used = 0, y = 0
    const end = () => {
        let x = Math.max(0, Math.round((width - used) / 2))
        for (const w of line) { out.push({ x: x, y: y }); x += w + gap }
        line = []; used = 0; y += height + gap
    }
    for (const w of widths) {
        if (line.length && used + gap + w > width) end()
        used += (line.length ? gap : 0) + w
        line.push(w)
    }
    if (line.length) end()
    return out
}
