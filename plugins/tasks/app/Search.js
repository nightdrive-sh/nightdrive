.pragma library
.import "Order.js" as Order

// Companion's page has this file too, as Status.js (config/companion/lib/sharedjs.py): plain JavaScript, no QML.

// The search (/, ⌘F, `tasks search`): every word in the title or the note, as `tasks list --query` (cli.py) and
// Claude's search find them, or a number (#42 or 42). Every project's, done ones too, under their project's name
// (`section`), the open first and Done last. A number alone is that task (`exact`, #6185): it comes first, a done one
// too, and its project's others after it, before those that only mention the number
function words(query) { return (query || "").toLowerCase().split(/\s+/).filter(w => w) }
function matches(t, ws) {
    const text = (t.title + "\n" + (t.note || "")).toLowerCase()
    return ws.every(w => text.indexOf(w) >= 0 || (/^#?\d+$/.test(w) && t.number === parseInt(w.replace("#", ""))))
}
function found(tasks, query) {
    const ws = words(query)
    if (!ws.length) return []
    const number = ws.length === 1 && /^#?\d+$/.test(ws[0]) ? parseInt(ws[0].replace("#", "")) : 0
    const asked = number ? tasks.find(t => t.number === number) : null
    const hit = tasks.filter(t => t !== asked && matches(t, ws)).map(t => Object.assign({}, t, { section: t.done ? "Done" : t.list }))
    // Its project's heading comes first with it, so that no project has two
    const first = asked ? [Object.assign({}, asked, { section: asked.list, exact: true })] : []
    const far = t => asked && t.list === asked.list ? 0 : 1
    const open = hit.filter(t => !t.done).sort((a, b) => far(a) - far(b) || a.list.localeCompare(b.list) || Order.byDue(a, b))
    return first.concat(open, hit.filter(t => t.done).sort((a, b) => (b.completed || "").localeCompare(a.completed || "")))
}
