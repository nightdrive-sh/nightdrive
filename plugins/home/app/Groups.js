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
