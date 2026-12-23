.pragma library
// What an action is called and shown as, which ones a control can have, and which control is next to another on the
// drawing. Plain functions of the store's data (Store.qml), so the drawing and the picker say the same.

// "ha.dim:light.study" → ["ha.dim", "light.study"]
function split(action) {
    const i = action.indexOf(":")
    return i < 0 ? [action, ""] : [action.slice(0, i), action.slice(i + 1)]
}

const HOME = { "ha.dim": "Home Assistant: dim a light", "ha.toggle": "Home Assistant: on and off", "ha.run": "Home Assistant: a scene or a script" }
const DOMAIN_ICONS = { light: "lightbulb", "switch": "toggle-left", fan: "fan", input_boolean: "toggle-left", scene: "clapperboard", script: "scroll-text" }
// A Claude run's states: the colour on the drawing and the word. The service's own (../lib/runs.py's LOOKS) are picked for
// the pads' lamps, whose pure green is glaring on a screen
const STATES = { working: ["#a45cff", "Working"], asking: ["#ff9e3d", "Asks you"], waiting: ["#ff9e3d", "Stopped"], done: ["#59d66f", "Ready"] }
const LEGEND = [STATES.working, [STATES.asking[0], "Asks you, or stopped"], STATES.done]
// A lit pad's colour, from the service's state
function light(live) {
    const run = STATES[live.state]
    return run ? run[0] : Qt.rgba(live.rgb[0] / 255, live.rgb[1] / 255, live.rgb[2] / 255, 1)
}

// A thing Home Assistant hasn't told of (not reached yet, renamed there): from its id
function guess(id) {
    const w = id.slice(id.indexOf(".") + 1).replace(/_/g, " ").trim()
    return w.charAt(0).toUpperCase() + w.slice(1)
}

// { action, name, short, icon, group, area, target } of an action, null for none. kinds: the command's actions by id, things: by id
function entry(action, kinds, things) {
    if (!action) return null
    const [kind, target] = split(action), a = kinds[kind]
    if (!a) return null
    if (!target) return { action: action, name: a.name, short: a.short || a.name, icon: a.icon, group: a.group, area: "", target: "" }
    const t = things[target], name = t ? t.name : guess(target)
    return { action: action, name: name, short: name, icon: DOMAIN_ICONS[target.split(".")[0]] || a.icon, group: HOME[kind] || a.group,
             area: t ? t.area : "", target: target }
}

// What a control can be given, in the picker's order. "" is No action, and null what it came with, when the user has
// picked something else; words narrow it, each of them anywhere in the name, the group or the room
function choices(control, kinds, things, words) {
    const all = []
    for (const id in kinds) {
        const a = kinds[id]
        if (a.for !== control.for || a.lit && !control.light || control.springs) continue
        if (!a.target) { all.push(entry(id, kinds, things)); continue }
        for (const t in things)
            if (a.target.indexOf(things[t].domain) >= 0 && (id !== "ha.dim" || things[t].dim)) all.push(entry(id + ":" + t, kinds, things))
    }
    const wanted = words.toLowerCase().split(/\s+/).filter(w => w)
    if (wanted.length)
        return all.filter(e => { const text = (e.name + " " + e.group + " " + e.area).toLowerCase(); return wanted.every(w => text.indexOf(w) >= 0) })
    const first = [{ action: "", name: "No action", icon: "circle-slash", group: "", area: "" }]
    if (control.start && control.start !== control.action) {
        const e = entry(control.start, kinds, things)
        if (e) first.push({ action: null, name: "As it came: " + e.name, icon: "rotate-ccw", group: "", area: "" })
    }
    return first.concat(all)
}

// The nearest control in a direction on the drawing (dx, dy: -1, 0 or 1), its index; -1 with none there
function nearest(controls, from, dx, dy) {
    const c = controls[from]
    if (!c) return controls.length ? 0 : -1
    const x = c.x + c.w / 2, y = c.y + c.h / 2
    let best = -1, score = Infinity
    controls.forEach((o, i) => {
        const ox = o.x + o.w / 2 - x, oy = o.y + o.h / 2 - y, along = ox * dx + oy * dy
        const off = Math.abs(ox * dy) + Math.abs(oy * dx), s = along + 2.5 * off
        // off < 3 along: what is straight beside it isn't also under it
        if (i !== from && along > 4 && off < 3 * along && s < score) { best = i; score = s }
    })
    return best
}
