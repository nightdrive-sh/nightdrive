.pragma library

// The rows a page shows, from its rows in pages/<id>.json and what its page says of them (SettingsPage's controls). They
// are plain data and change only when a row comes or goes: how each stands is asked by control(), so a slider being
// dragged isn't made anew by its own value.

function part(row, r) { return { id: row.id + ":" + r.id, of: row.id, part: r.id, name: r.name, glyph: r.glyph, section: row.section } }

// A list's rows stand in its row's place; without any the row itself says so
function expand(rows, controls) {
    const out = []
    for (const row of rows) {
        const c = controls[row.id]
        if (c && c.kind === "list" && c.rows.length) for (const r of c.rows) out.push(part(row, r))
        else out.push(row)
    }
    return out
}
// The rows of a row that is a page of its own: switches, but for one that names its kind
function inside(row, controls) {
    const c = controls[row.id]
    return c && c.kind === "page" ? c.rows.map(r => Object.assign(part(row, r), { section: "" })) : []
}
// How a row stands, or null: it opens elsewhere
function control(row, controls) {
    const c = controls[row.of || row.id]
    if (!c) return null
    if (!row.of) return c.kind === "list" ? { kind: "none", text: c.none || "" } : c
    const r = c.rows.find(r => r.id === row.part)
    return r ? Object.assign({ kind: c.kind === "page" ? "switch" : "check" }, r) : { kind: "none", text: "" }
}
// Where the row with this id is, a list's by the list's id too, or -1
function find(rows, id) {
    const i = rows.findIndex(r => r.id === id)
    return i >= 0 ? i : rows.findIndex(r => r.of && r.of === String(id).split(":")[0])
}
function at(rows, id) { return Math.max(0, find(rows, id)) }
