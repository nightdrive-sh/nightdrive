.pragma library

// Where a room goes in the sidebar (#5085), dragged (at: RoomDrop.qml) or with ⌘↑ ⌘↓ (step). A heading is only what
// neighbouring rooms share (their `group`), so a room takes the heading of the place it comes to: left with its own it
// would cut the one around it in two.
// Both give { to, group }: its index among the others, as `nighthome room move` takes it, and its heading ("" for none),
// or null when nothing would change.

// A room dropped this far under the last one, whose heading it would else share, stands under no heading
const APART = 14

function groupOf(r) { return r && r.group || "" }

// y: the pointer's height; rows: the rooms top to bottom, { id, group, head, top, bottom }, head the top of the heading
// over it (its own top without one); id: the dragged one's. Adds line, the height of the line that shows the place.
function at(y, rows, id) {
    const from = rows.findIndex(r => r.id === id)
    if (from < 0) return null
    const last = rows[rows.length - 1]
    let i, group, line              // before rows[i]
    if (y >= last.bottom + APART && groupOf(last)) { i = rows.length; group = ""; line = last.bottom + APART }
    else {
        // The first row whose upper half, or what is over it, has the pointer. A heading, or the gap after a heading's
        // rooms, is shared: its upper half is the end of what is above
        i = rows.findIndex(r => y < (r.top + r.bottom) / 2)
        if (i < 0) i = rows.length
        const below = rows[i], under = !!below && y >= (below.head + below.top) / 2
        const first = i === 0 && !under && groupOf(below) !== ""        // over the first heading: under none
        group = under ? groupOf(below) : first ? "" : groupOf(rows[i - 1] || below)
        line = under || i === 0 ? (under ? below.top : below.head) - 2 : rows[i - 1].bottom
    }
    const to = i > from ? i - 1 : i
    return to === from && group === groupOf(rows[from]) ? null : { to: to, group: group, line: line }
}

// One step up (d -1) or down (1): past a neighbour under the same heading, else first only over to the neighbour's
// heading (or none), and from under the first or the last heading out of it
function step(rooms, id, d) {
    const from = rooms.findIndex(r => r.id === id)
    if (from < 0) return null
    const own = groupOf(rooms[from]), next = rooms[from + d]
    if (!next) return own ? { to: from, group: "" } : null
    return groupOf(next) === own ? { to: from + d, group: own } : { to: from, group: groupOf(next) }
}
