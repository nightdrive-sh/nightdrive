.pragma library

// The rows a page shows, from its rows in pages/<id>.json and what its page says of them (SettingsPage's controls). They
// are plain data and change only when a row comes or goes: how each stands is asked by control(), so a slider being
// dragged isn't made anew by its own value, nor a network by its signal (a part's glyph is its control's).
// A part, a row of a list's or of a page inside the page, knows its way there: of, the JSON row's id, and path, the ids
// from it down. id is both together, so it is one row's alone.

function part(row, r, section, listed) {
    return { id: row.id + ":" + r.id, of: row.of || row.id, path: (row.path || []).concat([r.id]), listed: listed,
             name: r.name, title: r.title, icon: r.icon, section: section, comes: r.comes }
}

// A list's rows stand in its row's place; without any the row itself says so
function expand(rows, controls) {
    const out = []
    for (const row of rows) {
        const c = controls[row.id]
        if (c && c.kind === "list" && c.rows.length) for (const r of c.rows) out.push(part(row, r, row.section, true))
        else out.push(row)
    }
    return out
}
// The rows of a row that is a page of its own, itself in the page or in another such: under sections of their own
function inside(row, controls) {
    const c = control(row, controls)
    return c && c.kind === "page" ? c.rows.map(r => part(row, r, r.section || "", false)) : []
}
// How a row stands, or null: it opens elsewhere. A list's row is a check, a page's a switch, but for one that names its kind
function control(row, controls) {
    let c = controls[row.of || row.id]
    if (!c) return null
    if (!row.path) return c.kind === "list" ? { kind: "none", text: c.none || "" } : c
    for (const id of row.path) {
        const kind = c.kind === "page" ? "switch" : "check", r = (c.rows || []).find(r => r.id === id)
        if (!r) return { kind: "none", text: "" }
        c = Object.assign({ kind: kind }, r)
    }
    return c
}
// Where the row with this id is, a list's by the list's id too, or -1
function find(rows, id) {
    const i = rows.findIndex(r => r.id === id)
    return i >= 0 ? i : rows.findIndex(r => r.listed && r.of === String(id).split(":")[0])
}
// Where the picked row is now. A part only as itself: another device in its place isn't it
function follow(rows, was) { return was.path ? rows.findIndex(r => r.id === was.id) : find(rows, was.id) }
function at(rows, id) { return Math.max(0, find(rows, id)) }
