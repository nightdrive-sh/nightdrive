.pragma library
// What a block says of its entity (#5068): the glyph and the words for a state as the watch has it (lib/things.py).

// A number as short as it still says something: 21.48 → "21.5", 1234.5 → "1235", 0.042 → "0.04"
function num(v) {
    if (v === null || v === undefined) return ""
    const a = Math.abs(v), places = a >= 100 ? 0 : a >= 1 || a === 0 ? 1 : 2
    return String(Number(v.toFixed(places)))
}
// With its unit: "21.5 °C", "41 %"; degrees alone stay by the number
function withUnit(v, unit) { return num(v) + (!unit ? "" : unit === "°" ? unit : " " + unit) }

// The decimals a step needs ("0.5": 1), so a value set reads as it is
function stepped(v, step) {
    const s = String(step), dot = s.indexOf(".")
    return Number(v.toFixed(dot < 0 ? 0 : Math.min(4, s.length - dot - 1)))
}
// v moved to the nearest step from min, inside the limits
function snap(t, v) { return stepped(Math.max(t.min, Math.min(t.max, t.min + Math.round((v - t.min) / t.step) * t.step)), t.step) }
// A key's step of a slider: its own, or about a twentieth of the whole when that would take many presses
function keyStep(t) { return Math.max(t.step, Math.round((t.max - t.min) / 20 / t.step) * t.step) }

function word(s) { const t = String(s || "").replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1) }

const DOORS = ["door", "garage", "garage_door", "gate", "opening"]
const SENSORS = { temperature: "thermometer", humidity: "droplets", moisture: "droplets", water: "droplets", power: "zap", energy: "zap", battery: "battery",
    illuminance: "sun", motion: "eye", occupancy: "eye", presence: "user", smoke: "flame", gas: "flame", wind_speed: "wind",
    pressure: "gauge", lock: "lock", window: "app-window", carbon_dioxide: "wind", sound: "volume-2", problem: "triangle-alert" }

// The glyph of a thing in its state, when the user hasn't given one; fallback: its type's
function glyph(t, fallback) {
    if (!t) return fallback
    if (t.domain === "lock") return t.state === "locked" ? "lock" : "lock-open"
    if (t.domain === "cover") return t.kind === "garage" ? "warehouse" : DOORS.indexOf(t.kind) >= 0 ? (t.state === "closed" ? "door-closed" : "door-open") : "blinds"
    if (t.domain === "fan") return "fan"
    if (t.domain === "switch") return "power"
    if (t.domain === "input_boolean") return t.on ? "toggle-right" : "toggle-left"
    if (t.domain === "scene") return "sparkles"
    if (t.domain === "button" || t.domain === "input_button") return "circle-dot"
    if (t.domain === "binary_sensor" && DOORS.indexOf(t.kind) >= 0) return t.on ? "door-open" : "door-closed"
    if (t.domain === "sensor" || t.domain === "binary_sensor") return SENSORS[t.kind] || fallback
    return fallback
}

// What a sensor says
function reading(t) {
    if (t.domain === "binary_sensor") return t.word || word(t.state)
    if (t.value !== null && t.value !== undefined) return withUnit(t.value, t.unit)
    return word(t.state)
}
// A counting sensor's days, today's last, with what it has counted since Home Assistant's statistics of them end: s is
// { days, last, reset } (lib/days.py). A meter that began again from nothing meanwhile has counted all it shows, told
// as Home Assistant tells it: a total_increasing by its drop, a total by its last_reset
function days(t, s) {
    const out = Array.from(s.days), end = out.length - 1
    if (s.last === null || t.value === null || t.value === undefined) return out
    const again = t.counts === "total_increasing" ? t.value < 0.9 * s.last : t.reset !== null && t.reset !== undefined && Math.abs(t.reset - (s.reset || 0)) > 1000
    out[end] = (out[end] || 0) + (again ? t.value : t.value - s.last)
    return out
}
// "2026-12-14" → "Mon"
function weekday(date) {
    const p = String(date || "").split("-").map(Number)
    return p.length === 3 ? ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][new Date(p[0], p[1] - 1, p[2], 12).getDay()] : ""
}

// Under a heating's name: the temperature now and what it does ("20.6° · Heating")
function heating(t) {
    const doing = t.state === "off" ? "Off" : word(t.doing && t.doing !== "idle" ? t.doing : t.doing === "idle" ? "idle" : t.state)
    return (t.current === null ? "" : num(t.current) + "° · ") + doing
}
// How far a cover is: "60 %" between its ends, else its state
function coverWord(t) { return t.position !== null && t.position > 0 && t.position < 100 && t.state === "open" ? Math.round(t.position) + " % open" : word(t.state) }

// What ⏎ and a click on the name do, as the action `nighthome do` takes; "" for nothing
function press(t) {
    if (!t) return ""
    if (t.domain === "lock") return t.state === "unlocked" || t.state === "open" ? "lock" : t.state === "locked" || t.state === "jammed" ? "unlock" : ""
    if (t.domain === "cover") return t.state === "opening" || t.state === "closing" ? "stop" : t.state === "closed" ? "open" : "close"
    if (["switch", "input_boolean", "fan"].indexOf(t.domain) >= 0) return t.on ? "off" : "on"
    if (["scene", "script", "button", "input_button"].indexOf(t.domain) >= 0) return "run"
    return ""
}

// The question's words for an action (AskPanel)
const VERBS = { unlock: "Unlock", open: "Open", run: "Run", on: "Turn on", off: "Turn off", set: "Change" }
const VERB_GLYPHS = { unlock: "lock-open", open: "door-open", run: "play", on: "power", off: "power", set: "sliders-horizontal" }
