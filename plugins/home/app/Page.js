.pragma library
// A page (a room of home.json) as the window shows it (#5068): its sections and blocks, the places the keys go through,
// and the way from one to the next. Pure functions over the layout; what Home Assistant says comes in Blocks.js.

// The page's sections; one without any shows its lights as rows, each under its light's own id (lib/sections.py takes
// that id too, until the first edit writes the section out)
function sections(room) {
    if (!room) return []
    if (room.sections) return room.sections
    if (!room.lights.length) return []
    return [{ id: "", blocks: room.lights.map(l => ({ id: l.id, type: "light", entity: l.id, name: l.name })) }]
}

// Whether this Home can show the block: its type is in the list nighthome gave (lib/blocks.py) and its entities are of
// the kinds that type takes. Any other is a newer Home's, kept and shown as that
function known(types, b) {
    const spec = types[b.type]
    if (!spec) return false
    const ok = id => typeof id === "string" && /^[a-z_]+\.[a-z0-9_]+$/.test(id) && spec.domains.indexOf(id.split(".")[0]) >= 0
    return spec.many ? !b.entities || (b.entities.length > 0 && listed(b).every(ok)) : ok(b.entity)
}

// A block that came to a delegate has its list as Qt's own kind, not an Array
function listed(b) { return Array.from(b.entities) }

// The entities a block shows; a group of lights without its own list stands for the page's
function entities(types, room, b) {
    if (!known(types, b)) return []
    return types[b.type].many ? (b.entities ? listed(b) : room.lights.map(l => l.id)) : [b.entity]
}

// Every entity on any page, once, in a fixed order: what the watch follows
function followed(types, rooms) {
    const seen = {}
    for (const r of rooms) {
        for (const l of r.lights) seen[l.id] = true
        for (const s of r.sections || []) for (const b of s.blocks) for (const e of entities(types, r, b)) seen[e] = true
    }
    return Object.keys(seen).sort()
}

// The sensors of a page that draw their last day
function graphs(types, room) {
    const out = []
    for (const s of sections(room)) for (const b of s.blocks)
        if (b.type === "sensor" && b.graph && known(types, b) && out.indexOf(b.entity) < 0) out.push(b.entity)
    return out
}

// How many cards wide a block is among `columns` of them: never more than the page has room for. A width
// this Home doesn't know (a newer Home's block comes as it was written) is one card, so the block still shows
function span(b, columns) { return b.width === "full" ? columns : Number.isInteger(b.width) ? Math.max(1, Math.min(columns, b.width)) : 1 }

// The cards' widths in order (#5098): the cards of a line share the whole page between them, each by how many cards wide
// it is, so nothing is left empty at a line's end. spans: how many cards wide each is, `columns` for one that takes a
// line of its own. A line's cards stand on whole pixels and end at the page's edge, where Flow begins the next line
function widths(spans, columns, width, gap) {
    const out = []
    let at = 0
    for (const n of lines(spans, columns)) {
        const line = spans.slice(at, at + n), one = (width + gap) / line.reduce((a, b) => a + b, 0)
        let from = 0
        for (const s of line) { out.push(Math.max(0, Math.round((from + s) * one) - Math.round(from * one) - gap)); from += s }
        at += n
    }
    return out
}

// How many cards each line has: as few lines as they fit on in their order, and those as even as can be, the longer ones
// first. Filled one after another, seven would go as six and one, and that one be as wide as the page
function lines(spans, columns) {
    const n = spans.length
    if (!n) return []
    let count = 1, used = 0
    for (const s of spans) { if (used + s > columns) { count++; used = 0 } used += s }
    // best[i]: the cards from i on in `l` lines, { cost, take }: the squares of the lines' sums are least when even
    let best = Array.from({ length: n + 1 }, (_, i) => ({ cost: i === n ? 0 : Infinity, next: null, take: 0 }))
    for (let l = 1; l <= count; l++) {
        best = best.map((_, i) => {
            let pick = { cost: Infinity, next: null, take: 0 }
            for (let j = i, sum = 0; j < n && (sum += spans[j]) <= columns; j++) {
                const cost = sum * sum + best[j + 1].cost
                if (cost <= pick.cost && cost < Infinity) pick = { cost: cost, next: best[j + 1], take: j + 1 - i }
            }
            return pick
        })
    }
    const out = []
    for (let b = best[0]; b && b.take; b = b.next) out.push(b.take)
    return out
}

function sectionKey(s) { return "s:" + s.id }
function memberKey(b, id) { return b.id + "/" + id }
// A section has a heading when it has a name, or when it must have one to be opened or filled
function headed(s) { return !!s.title || !!s.closed || !s.blocks.length }
// open: key → true or false, as the user left it; else closed sections and all groups start closed
function isOpen(open, key, s) { return open[key] !== undefined ? open[key] : s ? !s.closed : false }

// What the keys go through, in order: [{ key, kind: "section" | "block" | "member", section, block, id }]
function places(types, room, open) {
    const out = []
    for (const s of sections(room)) {
        if (headed(s)) out.push({ key: sectionKey(s), kind: "section", section: s })
        if (!isOpen(open, sectionKey(s), s)) continue
        for (const b of s.blocks) {
            out.push({ key: b.id, kind: "block", section: s, block: b })
            if (b.type === "lights" && isOpen(open, b.id))
                for (const id of entities(types, room, b)) out.push({ key: memberKey(b, id), kind: "member", section: s, block: b, id: id })
        }
    }
    return out
}

// The place to go to from rects[at] by a key: rects are the places' { x, y, width, height } on the page, in order. Rows
// make it the one above or below; cards the nearest of the next row, or the neighbour at the side. -1: none that way
function nearest(rects, at, dx, dy) {
    const from = rects[at]
    if (!from) return -1
    const mid = from.x + from.width / 2
    let best = -1, far = Infinity, off = Infinity
    for (let i = 0; i < rects.length; i++) {
        const r = rects[i]
        if (i === at || !r) continue
        let d, o
        if (dy) {
            d = dy > 0 ? r.y - (from.y + from.height) : from.y - (r.y + r.height)
            // How far it is to the side: none when it is under or over this one's middle
            o = mid >= r.x && mid <= r.x + r.width ? 0 : Math.abs(r.x + r.width / 2 - mid)
        } else {
            d = dx > 0 ? r.x - (from.x + from.width) : from.x - (r.x + r.width)
            if (r.y >= from.y + from.height || r.y + r.height <= from.y) continue      // not beside it
            o = Math.abs(r.y - from.y)
        }
        if (d < -1) continue
        if (d < far - 1 || (Math.abs(d - far) <= 1 && o < off)) { best = i; far = d; off = o }
    }
    return best
}

// Where ⌘↑ ⌘↓ take a block: { section, index } among its section's blocks, over its edge into the next one; null at
// the page's ends
function moved(room, place, d) {
    const all = sections(room), si = all.findIndex(s => s.id === place.section.id)
    const i = place.section.blocks.findIndex(b => b.id === place.block.id), to = i + d
    if (to >= 0 && to < place.section.blocks.length) return { section: place.section.id, index: to }
    const next = all[si + d]
    return next ? { section: next.id, index: d > 0 ? 0 : next.blocks.length } : null
}
