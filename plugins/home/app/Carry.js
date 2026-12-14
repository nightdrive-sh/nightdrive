.pragma library
.import "Rows.js" as Rows
// Where a block dragged over its page would go (#5095, #5096). Pure functions over the page as it lies (RoomPage.laidOut):
// [{ id, at, row, column, line, rect, head, open, cards, wide, gap, count, blocks: [{ id, rect }] }], a rect { x, y, width, height } on the page,
// row, column and line where it stands (Rows.slots), wide how wide a line of its blocks is.

function off(v, from, size) { return v < from ? from - v : v > from + size ? v - from - size : 0 }

// The sections of the line of the page nearest the point, and of those the nearest column's: under a short column the
// free space is that column's, not its taller neighbour's
function lineAt(p, secs) {
    let best = [], far = Infinity
    for (const n of new Set(secs.map(s => s.line))) {
        const on = secs.filter(s => s.line === n), top = Math.min(...on.map(s => s.rect.y)), end = Math.max(...on.map(s => s.rect.y + s.rect.height))
        if (off(p.y, top, end - top) < far) { best = on; far = off(p.y, top, end - top) }
    }
    return best
}
function nearestOf(list, far) {
    let best = null
    for (const x of list) if (!best || far(x) < far(best)) best = x
    return best
}
function sectionAt(p, secs) {
    const line = lineAt(p, secs), beside = nearestOf(line, s => off(p.x, s.rect.x, s.rect.width))
    return nearestOf(line.filter(s => s.column === beside.column), s => off(p.y, s.rect.y, s.rect.height))
}

// The place nearest the point p for the block `key`: { section, index, mark }, index the gap among the section's blocks
// as they are now, mark what shows it: a line between two blocks, or a frame around the heading of a section that is
// closed or empty, or whose heading the pointer is on (its top). null: it is there already
function aim(p, secs, key) {
    const s = secs.length ? sectionAt(p, secs) : null
    if (!s) return null
    const own = s.blocks.findIndex(b => b.id === key)
    const to = (index, mark) => own >= 0 && (index === own || index === own + 1) ? null : { section: s.id, index: index, mark: mark }
    if (s.head && (!s.blocks.length || p.y < s.head.y + s.head.height)) return to(s.open ? 0 : s.count, Object.assign({ frame: true }, s.head))
    // The nearest line of blocks, and on it the nearest block
    let at = -1, dy = Infinity, dx = Infinity
    s.blocks.forEach((b, i) => {
        const y = off(p.y, b.rect.y, b.rect.height), x = off(p.x, b.rect.x, b.rect.width)
        if (y < dy || (y === dy && x < dx)) { at = i; dy = y; dx = x }
    })
    if (at < 0) return null
    // Beside a card; over or under a row, and a card that has its line to itself
    // (the cards' widths are rounded down, so a full one is a few px short of the line's)
    const r = s.blocks[at].rect, thick = 3, beside = s.cards && r.width < s.wide - s.gap - 1
    const after = beside ? p.x > r.x + r.width / 2 : p.y > r.y + r.height / 2
    const edge = (start, size, most, least) => Math.max(least, Math.min(most - thick, (after ? start + size + s.gap / 2 : start - s.gap / 2) - thick / 2))
    return to(after ? at + 1 : at, beside ? { x: edge(r.x, r.width, s.rect.x + s.rect.width, s.rect.x), y: r.y, width: thick, height: r.height }
                                          : { x: r.x, y: edge(r.y, r.height, Infinity, 0), width: r.width, height: thick })
}

// The index `block move` takes: the place once the block is out of where it was
function landing(secs, key, to) {
    const s = secs.find(x => x.id === to.section), own = s.blocks.findIndex(b => b.id === key)
    return own >= 0 && own < to.index ? to.index - 1 : to.index
}

// Where a dragged section would go (#5129): { side, section, mark } as `nighthome section put` takes it. own: its place in
// the list, rows: Rows.shape. At a column's side a new column, at a row's edge a new row, else over or under the section
// there; a section with its row to itself has rows over and under it. null: it is there already, or the row is full
function aimSection(p, secs, rows, own, width) {
    const s = secs.length ? sectionAt(p, secs) : null
    if (!s) return null
    const line = lineAt(p, secs), top = Math.min(...line.map(x => x.rect.y)), bottom = Math.max(...line.map(x => x.rect.y + x.rect.height))
    const thick = 3, gap = 7, r = s.rect
    const to = (side, mark) => Rows.still(rows, own, side, s.at) ? null : { side: side, section: s.id, mark: mark }
    const zone = Math.min(64, r.width * 0.2), side = p.x < r.x + zone ? "left" : p.x > r.x + r.width - zone ? "right" : ""
    const across = (side, y) => to(side, { x: 0, y: Math.max(0, y - thick / 2), width: width, height: thick })
    // The row's edges, where no line of the same row goes on
    const more = d => secs.some(x => x.row === s.row && x.line === s.line + d)
    const alone = rows[s.row].length === 1, reach = 10
    if (!alone && p.y < top + reach && !more(-1)) return across("above", top - gap)
    if (!alone && p.y > bottom - reach && !more(1)) return across("below", bottom + gap)
    if (side && Rows.roomy(rows, own, s.at)) {
        const x = side === "left" ? r.x : r.x + r.width
        return to(side, { x: Math.max(0, Math.min(width - thick, x - thick / 2)), y: top, width: thick, height: bottom - top })
    }
    const after = p.y > r.y + r.height / 2
    if (alone) return after ? across("below", bottom + gap) : across("above", top - gap)
    return to(after ? "under" : "over", { x: r.x, y: Math.max(0, (after ? r.y + r.height + gap : r.y - gap) - thick / 2), width: r.width, height: thick })
}
