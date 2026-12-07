.pragma library

// Where in Files' sidebar a drag would land (SidebarDrop, #4569), from the pointer's height and the rows' places.
// rows, top to bottom: { kind: place|bookmark|device|trash, path, top, bottom }, or { kind: "slot", group, top, bottom }.
// how: { folders: only folders are dragged (null: not known yet), own: it is one of the sidebar's rows, paths: what is }.
// Gives one of
// - { kind, path }: into that row's folder (or the trash)
// - { group: places|bookmarks, before, line, slot }: kept in the sidebar, before that path or at the group's end (""),
//   line the height of the line that shows it; slot: the group's Slot shows it instead
// - null: nothing would happen

// A row's upper and lower third are the places before and after it, with its middle the folder itself: between two rows
// there is then twice as much room as on one, as moving a folder by mistake is the worse slip of the two
const EDGE = 1 / 3

function groupOf(r) {
    return !r ? "" : r.kind === "slot" ? r.group : r.kind === "place" ? "places" : r.kind === "bookmark" ? "bookmarks" : ""
}
function beside(rows, r, upper) {
    const next = rows[rows.indexOf(r) + 1]
    return { group: groupOf(r), before: upper ? r.path : next && next.kind === r.kind ? next.path : "",
             line: upper ? r.top - 2 : r.bottom, slot: false }
}
function end(rows, group) {
    const all = rows.filter(r => groupOf(r) === group)
    const last = all[all.length - 1]
    if (last) return { group: group, before: "", line: last.bottom, slot: last.kind === "slot" }
    // No bookmarks and no slot: a little under the first group, so that it doesn't look like that one's end
    const above = rows.filter(r => groupOf(r) === "places").pop()
    return { group: group, before: "", line: above ? above.bottom + 8 : rows.length ? rows[0].top - 2 : 0, slot: false }
}

function at(y, rows, how) {
    const hit = rows.find(r => y >= r.top && y < r.bottom)
    if (hit && hit.kind === "slot") return how.folders ? end(rows, hit.group) : null
    if (hit) {
        const itself = hit.path !== "" && how.paths.indexOf(hit.path) >= 0
        if (groupOf(hit) && how.folders !== false) {
            const edge = (hit.bottom - hit.top) * (how.own ? 0.5 : EDGE)
            const upper = y < hit.top + edge
            // Not known yet whether they are folders: an edge does nothing, rather than move what was to be a bookmark
            if (upper || y >= hit.bottom - edge) return itself || !how.folders ? null : beside(rows, hit, upper)
        }
        if (how.own || itself) return null
        return hit.path || hit.kind === "trash" ? { kind: hit.kind, path: hit.path } : null     // a disk not mounted: none
    }
    if (!how.folders) return null
    const below = rows.find(r => r.top > y)
    const above = rows.filter(r => r.bottom <= y).pop()
    // The free space under the rows; a row of the sidebar's own let go there stays where it was
    if (!below) return how.own ? null : end(rows, "bookmarks")
    const a = groupOf(above), b = groupOf(below)
    const near = above && y - above.bottom <= below.top - y ? above : below
    if (b && (a || !above)) return near.kind === "slot" ? end(rows, near.group) : beside(rows, near, near === below)
    if (a === "places" && near === above && above.kind !== "slot") return beside(rows, above, false)
    if (a) return end(rows, "bookmarks")
    return null                           // among the disks and the trash
}

// Whether a slot that takes height px at top can open with the pointer at y without moving a row from under it or onto
// it: the rows from top to bottom (the last one's) go down by that much
function roomFor(y, top, bottom, height) { return y < top || y >= bottom + height }
