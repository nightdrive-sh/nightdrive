.pragma library
// What a light group shows (#5066): worked out from its own lights, not from Home Assistant's state of the group. A Hue
// room's or zone's brightness there can be just the last light changed in it: one lamp dimmed to 69 % moved every group
// it is in to 69 %, with the others still at 100 %. lights: id → the watch's { on, bright, dimmable, state, members }.

// The lights a light stands for: itself, or a group's members (a group within a group opened too), only those known.
// A group none of whose members is known stands for itself.
function leaves(lights, id, seen) {
    seen = seen || {}
    if (seen[id]) return []
    seen[id] = true
    const l = lights[id]
    if (!l) return []
    let out = []
    for (const m of l.members || []) out = out.concat(leaves(lights, m, seen))
    return out.length ? out : [id]
}

// The state to show of id: a group is on when any of its lights is, as bright as the average of those that are on
function shown(lights, id) {
    const l = lights[id]
    if (!l || !(l.members || []).length || l.state === "unavailable") return l || null
    const own = leaves(lights, id).filter(m => m !== id && lights[m].state !== "unavailable").map(m => lights[m])
    if (!own.length) return l
    const lit = own.filter(m => m.on)
    // One that only switches counts as 100 %, which would pull the average up: left out when others dim
    const dims = lit.filter(m => m.dimmable), of = dims.length ? dims : lit
    return Object.assign({}, l, { on: lit.length > 0, state: lit.length ? "on" : "off",
                                  bright: of.length ? of.reduce((sum, m) => sum + m.bright, 0) / of.length : 0 })
}

// ids and the lights they stand for, each once: what a switch of ids changes
function reached(lights, ids) {
    const out = {}
    for (const id of ids) { out[id] = true; for (const m of leaves(lights, id)) out[m] = true }
    return Object.keys(out)
}

// Several lights as one block (#5068), a group among them opened to its own: { on, bright (of those on), dimmable,
// usable (one at least can be reached), lit (how many are on), of (how many there are) }
function together(lights, ids) {
    const own = {}
    for (const id of ids) for (const m of leaves(lights, id)) own[m] = lights[m]
    const all = Object.keys(own).map(m => own[m])
    const reach = all.filter(l => l.state !== "unavailable"), lit = reach.filter(l => l.on)
    const dims = lit.filter(l => l.dimmable), of = dims.length ? dims : lit
    return { on: lit.length > 0, bright: of.length ? of.reduce((sum, l) => sum + l.bright, 0) / of.length : 0,
             dimmable: reach.some(l => l.dimmable), usable: reach.length > 0, lit: lit.length, of: all.length }
}

// The per cent a key's step takes a light (or several as one) to: 10 a step, from off → at 10; toEnd: the lowest or full
function stepped(l, d, toEnd) {
    if (toEnd) return d > 0 ? 100 : 1
    const now = l.on ? Math.round(l.bright * 100) : 0
    return Math.max(d < 0 && now > 10 ? 1 : 0, Math.min(100, now + 10 * d))
}
