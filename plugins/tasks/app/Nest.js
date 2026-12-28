.pragma library
.import "Order.js" as Order

// Companion's page has this file too, as Status.js (config/companion/lib/sharedjs.py): plain JavaScript, no QML.
// Tasks inside others as rows under them, in the list views. shell.qml and Companion's taskstatus.js call nest() on
// the rows Status.js's shown() gives.

// How many rows of their own Today's or Upcoming's tasks make (nest): the sidebar's count as the heading's (#4120)
function ownRows(rows) {
    const here = {}
    for (const r of rows) here[r.id] = true
    return rows.filter(r => !(r.parent && here[r.parent] && r.parent !== r.id)).length
}

// Every list view, a project's, Today, Upcoming and the search (#4120, #4175): a row with open tasks inside has their
// count as a chip (InnerChip), and while it is open (open: {id: true}, InnerFold.qml) all its open inner tasks are
// rows under it, indented, the view's or not; done ones are only in the count. A row with one of its tasks above it in
// the view (its parent, or that one's parent) isn't a row of its own but goes under that one, so it isn't shown twice.
// One whose tasks aren't in the view stays a row of its own and names the task it is in (`inside`). Every row gets
// its `depth` and `nested`, the number of open tasks under it; an inner row takes its parent's heading (`section`), so
// Upcoming's days stay in one piece, and keeps its own in `ownSection` for its due (dueText). Other views are as they were
// In the search nothing found stays out of sight (#6185): one goes under its task only where the tasks between are open,
// else it is a row of its own with its `inside`. Nothing is opened for it, so the folds are as they were after the search
const NESTED_VIEWS = { list: true, today: true, upcoming: true, search: true }
function nest(rows, view, tasks, open) {
    if (!view || !NESTED_VIEWS[view.kind]) return rows
    const here = {}, byId = {}, kids = {}
    for (const r of rows) here[r.id] = r
    for (const t of tasks) byId[t.id] = t
    for (const t of tasks) if (t.parent && t.parent !== t.id && !t.done) (kids[t.parent] = kids[t.parent] || []).push(t)
    for (const id in kids) kids[id].sort((a, b) => Order.cmp(a.order, b.order) || (a.number || 0) - (b.number || 0))
    const finds = view.kind === "search"
    // Under a task of the view, through open ones only: a done one between them isn't opened, and would hide it
    function under(r) {
        if (r.done || r.exact) return false
        let p = r.parent
        for (let n = 0; p && p !== r.id && n < 50; n++) {
            const up = byId[p]
            if (!up || up.done || (finds && !(open && open[p]))) return false
            if (here[p]) return true
            p = up.parent
        }
        return false
    }
    const out = [], seen = {}
    function put(r, depth, section) {
        if (seen[r.id]) return
        seen[r.id] = true
        const inner = kids[r.id] || []
        const row = Object.assign({}, here[r.id] || r, { depth: depth, nested: inner.length })
        if (depth && section !== undefined && section !== row.section) { row.ownSection = row.section || ""; row.section = section }
        const up = !depth && r.parent ? byId[r.parent] : null
        if (up) row.inside = { number: up.number || 0, title: up.title || "" }
        out.push(row)
        if (open && open[r.id]) for (const k of inner) put(k, depth + 1, row.section)
    }
    for (const r of rows) if (!under(r)) put(r, 0, r.section)
    return out
}
