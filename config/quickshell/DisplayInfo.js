.pragma library
// What hypr/scripts/display says, for the top bar's DisplayMenu and the launcher's DisplayLevels.

// `display list`: "name\tdesc\tscale\tvalue:size\t…" → [{ name, desc, scale, opts: [{ value, size }] }]. The desk's own
// screens: a virtual one (HEADLESS-*, an iPad over VNC) has its size and place from its plugin
function list(text) {
    return text.split("\n").map(l => l.split("\t")).filter(f => f.length >= 4 && !/^HEADLESS-/.test(f[0])).map(f => ({
        name: f[0], desc: f[1], scale: parseFloat(f[2]),
        opts: f.slice(3).map(o => { const [v, size] = o.split(":"); return { value: parseFloat(v), size: size.replace("×", " × ") } }) }))
}

// `display rates`: "name\tcurrent\tchosen\thz\t…" → { name: { chosen: hz or "auto", hz: [...] } }
function rates(text) {
    const r = {}
    for (const f of text.split("\n").map(l => l.split("\t")).filter(f => f.length >= 3))
        r[f[0]] = { chosen: rate(f[2]), hz: f.slice(3).map(parseFloat) }
    return r
}
function rate(v) { return v === "auto" ? "auto" : parseFloat(v) }

// The commands' arguments that choose, and the lists as they are then: shown at once, before Hyprland has reloaded.
// A rate is on trial (--keep), kept or back by itself: one the cable can't carry leaves the screen dark (#4747)
function scaleArgs(name, value) { return ["scale", name, String(value)] }
function rateArgs(name, value) { return ["rate", name, value].concat(value === "auto" ? [] : ["--keep"]) }
function withScale(displays, name, value) { return displays.map(d => d.name === name ? Object.assign({}, d, { scale: value }) : d) }
function withRate(rates, name, value) {
    const r = Object.assign({}, rates)
    r[name] = Object.assign({}, r[name], { chosen: rate(value) })
    return r
}
