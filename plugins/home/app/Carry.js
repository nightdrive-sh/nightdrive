.pragma library
// Where a block dragged over its page would go (#5095, #5096). Pure functions over the page as it lies (RoomPage.laidOut):
// [{ id, rect, head, open, cards, line, gap, count, blocks: [{ id, rect }] }], a rect { x, y, width, height } on the page,
// line how wide a line of its blocks is.

function off(v, from, size) { return v < from ? from - v : v > from + size ? v - from - size : 0 }

// The place nearest the point p for the block `key`: { section, index, mark }, index the gap among the section's blocks
// as they are now, mark what shows it: a line between two blocks, or a frame around the heading of a section that is
// closed or empty, or whose heading the pointer is on (its top). null: it is there already
function aim(p, secs, key) {
    let s = null
    for (const x of secs) if (!s || off(p.y, x.rect.y, x.rect.height) < off(p.y, s.rect.y, s.rect.height)) s = x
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
    const r = s.blocks[at].rect, thick = 3, beside = s.cards && r.width < s.line - s.gap - 1
    const after = beside ? p.x > r.x + r.width / 2 : p.y > r.y + r.height / 2
    const edge = (start, size, most) => Math.max(0, Math.min(most - thick, (after ? start + size + s.gap / 2 : start - s.gap / 2) - thick / 2))
    return to(after ? at + 1 : at, beside ? { x: edge(r.x, r.width, s.rect.width), y: r.y, width: thick, height: r.height }
                                          : { x: r.x, y: edge(r.y, r.height, Infinity), width: r.width, height: thick })
}

// The index `block move` takes: the place once the block is out of where it was
function landing(secs, key, to) {
    const s = secs.find(x => x.id === to.section), own = s.blocks.findIndex(b => b.id === key)
    return own >= 0 && own < to.index ? to.index - 1 : to.index
}
