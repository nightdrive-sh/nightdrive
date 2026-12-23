.pragma library
.import "Chips.js" as Chips
.import "Rows.js" as Rows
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

// The row of chips under the page's title (#5128), and the key of one's place: apart from the blocks' ids
function chips(room) { return room && room.chips ? Array.from(room.chips) : [] }
function chipKey(c) { return "c:" + c.id }

// The entities a block shows; a group of lights without its own list stands for the page's
function entities(types, room, b) {
    if (!known(types, b)) return []
    return types[b.type].many ? (b.entities ? listed(b) : room.lights.map(l => l.id)) : [b.entity]
}

// Every entity on any page, once, in a fixed order: what the watch follows. domains: those a chip takes (lib/chips.py)
function followed(types, rooms, domains) {
    const seen = {}
    for (const r of rooms) {
        for (const l of r.lights) seen[l.id] = true
        for (const c of chips(r)) if (Chips.known(domains || [], c)) seen[c.entity] = true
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

// Those that show their last days as bars
function daily(types, room) {
    const out = []
    for (const s of sections(room)) for (const b of s.blocks)
        if (b.type === "sensor" && b.days && known(types, b) && out.indexOf(b.entity) < 0) out.push(b.entity)
    return out
}

// How many cards wide a block is among `columns` of them: never more than the page has room for. A width
// this Home doesn't know (a newer Home's block comes as it was written) is one card, so the block still shows
function span(b, columns) { return b.width === "full" ? columns : Number.isInteger(b.width) ? Math.max(1, Math.min(columns, b.width)) : 1 }

// The cards' widths in order (#5098): they stand on a grid of the page's whole width, each as many of its columns wide
// as its span, and go to the next line when this one is full. The grid has as many columns as fit (`columns`), or only
// as many as the cards take when they all fit on one line, so three share the page a third each; a shorter line under a
// full one keeps the columns above it rather than stretching. spans: how many columns each is, `columns` for one that
// takes a line of its own, which doesn't change the others' columns. Edges are rounded from the line's start, so the columns line up and a full line ends at the
// page's edge, where Flow begins the next
function widths(spans, columns, width, gap) {
    // The longest line of cards: one of the whole page (a full card, an open group) is a line of its own and no measure
    // of the others, which would else stand on columns as narrow as a page of them can have
    let used = 0, line = 0
    for (const s of spans) {
        if (s >= columns) { line = 0; continue }
        if (line + s > columns) line = 0
        line += s
        used = Math.max(used, line)
    }
    const one = (width + gap) / (used || columns)
    const out = []
    let from = 0
    for (const s of spans) {
        if (s >= columns) { out.push(Math.max(0, width)); from = columns; continue }
        if (from + s > columns) from = 0
        out.push(Math.max(0, Math.round((from + s) * one) - Math.round(from * one) - gap))
        from += s
    }
    return out
}

// How a block is drawn (#5099): its own look, when its type has that one, else as its section shows them
function look(types, s, b) {
    const spec = types[b.type]
    return spec && b.look && (spec.looks || []).indexOf(b.look) >= 0 ? b.look : s.view === "cards" ? "tile" : "row"
}
// Whether any block of the page is drawn as a tile: every row has the cards' ground then, in a section of its own too
// (#5126). A closed section's count as well, so folding one doesn't change the rest of the page
function tiled(types, room) { return sections(room).some(s => s.blocks.some(b => look(types, s, b) === "tile")) }
// The looks the block may take, in their order: [] for one this Home can't show
function looks(types, b) { return known(types, b) ? Array.from(types[b.type].looks || []) : [] }

function sectionKey(s) { return "s:" + s.id }
function memberKey(b, id) { return b.id + "/" + id }
// A section has a heading when it has a name, or when it must have one to be opened or filled
function headed(s) { return !!s.title || !!s.closed || !s.blocks.length }
// open: key → true or false, as the user left it; else closed sections and all groups start closed. true: all are open
function isOpen(open, key, s) { return open === true ? true : open[key] !== undefined ? open[key] : s ? !s.closed : false }

// What the keys go through, in order: [{ key, kind: "chip" | "section" | "block" | "member", chip, section, block, id }]
function places(types, room, open) {
    const out = chips(room).map(c => ({ key: chipKey(c), kind: "chip", chip: c }))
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

// The place to go to from rects[at] by a key: rects are the places' { x, y, width, height, lane } on the page, in order.
// lane: the slot (Rows.slots) of the column it is in, none for a chip. Up and down stay over or under the column; to the
// side it is the neighbour in the column, else what is level with it in the next one (#5129). -1: none that way
function nearest(rects, at, dx, dy) {
    const from = rects[at]
    if (!from) return -1
    const mid = from.x + from.width / 2, lane = from.lane
    let best = -1, far = Infinity, off = Infinity
    for (let i = 0; i < rects.length; i++) {
        const r = rects[i]
        if (i === at || !r) continue
        let d, o
        if (dy) {
            if (lane && r.lane && (r.lane.x >= lane.x + lane.width || r.lane.x + r.lane.width <= lane.x)) continue
            d = dy > 0 ? r.y - (from.y + from.height) : from.y - (r.y + r.height)
            // How far it is to the side: none when it is under or over this one's middle
            o = mid >= r.x && mid <= r.x + r.width ? 0 : Math.abs(r.x + r.width / 2 - mid)
        } else {
            if (lane && r.lane && (r.lane.line !== lane.line || r.lane.column !== lane.column)) continue
            d = dx > 0 ? r.x - (from.x + from.width) : from.x - (r.x + r.width)
            if (r.y >= from.y + from.height || r.y + r.height <= from.y) continue      // not beside it
            o = Math.abs(r.y - from.y)
        }
        if (d < -1) continue
        if (d < far - 1 || (Math.abs(d - far) <= 1 && o < off)) { best = i; far = d; off = o }
    }
    return best < 0 && dx && lane ? across(rects, at, dx) : best
}
// In the column beside: the one level with it (or the nearest up or down when the column is shorter), the first on its line
function across(rects, at, dx) {
    const from = rects[at]
    let best = -1, how = null
    rects.forEach((r, i) => {
        if (!r || !r.lane || r.lane.line !== from.lane.line || r.lane.column !== from.lane.column + dx) return
        const now = [Math.max(0, r.y - from.y - from.height + 1, from.y - r.y - r.height + 1), dx > 0 ? r.x : -(r.x + r.width), Math.abs(r.y - from.y)]
        const k = how ? now.findIndex((v, j) => Math.abs(v - how[j]) > 1) : 0
        if (!how || (k >= 0 && now[k] < how[k])) { best = i; how = now }
    })
    return best
}

// Where ⌥↑ ⌥↓ take a block: { section, index } among its section's blocks, over its edge into the next one in its column
// or in the row that way; null at the page's ends. slots: where the sections stand (Rows.slots), else under each other
function moved(room, place, d, slots) {
    const all = sections(room), si = all.findIndex(s => s.id === place.section.id)
    const i = place.section.blocks.findIndex(b => b.id === place.block.id), to = i + d
    if (to >= 0 && to < place.section.blocks.length) return { section: place.section.id, index: to }
    const next = all[Rows.beyond(slots || Rows.slots(all, 0, 0), si, d)]
    return next ? { section: next.id, index: d > 0 ? 0 : next.blocks.length } : null
}
