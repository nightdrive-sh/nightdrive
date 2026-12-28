.pragma library

// Companion's page has this file too, as Status.js (config/companion/lib/sharedjs.py): plain JavaScript, no QML.
// The tasks' order, for every view (Status.js), the search (Search.js) and the tasks inside others (Nest.js).

// A project's tasks, and Today's: the soonest due first (an overdue one before them all). Jari 29.11.: a due says what
// comes next better than an order kept by hand. Those due at the same time (the same day without a time, or the same
// day and time) are in the user's own order (#3941), and those without a due come after them in it (order.py: ⌥↑ ⌥↓
// and a drag, Reorder.qml), as the old window's list. Among them priority first (#4871): high, normal, low, or the tier a
// move put a task in (rank, lib/order.py), so one dragged by hand stays where it was dropped
function rank(t) { return t.rank === undefined ? 1 : t.rank }
function byDue(a, b) {
    if (!!a.due !== !!b.due) return a.due ? -1 : 1
    return (a.due && b.due ? a.due.localeCompare(b.due) : 0) || rank(a) - rank(b) || cmp(a.order, b.order)
        || (a.number || 0) - (b.number || 0)
}

// The list's own order (order.py's key: a number or a string), as Python sorts it
function cmp(a, b) { return a === b ? 0 : a === undefined || a === null ? 1 : b === undefined || b === null ? -1 : a < b ? -1 : 1 }
