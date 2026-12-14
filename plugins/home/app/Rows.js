.pragma library
// Where a page's sections stand (#5129): rows of columns of stacked sections, from each section's plain numbers `row`,
// `column` and `share`. lib/rows.py has what they mean, and changes them; here they are read the same way
// (rows_test.py) and laid out in the window's width. Pure functions. A section is named by its place in the list.

const MAX_COLUMNS = 6, MAX_SHARE = 4
const MIN_WIDTH = 270                 // px: a column under this, and its row shows fewer columns

function whole(v) { return typeof v === "number" && Number.isInteger(v) ? v : null }
function shareOf(sections, column) {
    for (const i of column) { const n = whole(sections[i].share); if (n !== null) return Math.max(1, Math.min(MAX_SHARE, n)) }
    return 1
}

// The page as [row], a row [column], a column [index, …]: no empty ones
function shape(sections) {
    const rows = []
    let last = -Infinity, loose = 0
    sections.forEach((s, i) => {
        const n = whole(s.row)
        if (n === null) { rows.push({ at: last, loose: ++loose, all: [i] }); return }
        last = n
        const row = rows.find(r => r.at === n && !r.loose)
        if (row) row.all.push(i)
        else rows.push({ at: n, loose: 0, all: [i] })
    })
    rows.sort((a, b) => a.at === b.at ? a.loose - b.loose : a.at < b.at ? -1 : 1)
    const out = []
    for (const row of rows) {
        const columns = []
        for (const i of row.all) {
            const n = whole(sections[i].column), at = n === null ? 1 : n, c = columns.find(x => x.at === at)
            if (c) c.all.push(i)
            else columns.push({ at: at, all: [i] })
        }
        const ordered = columns.sort((a, b) => a.at - b.at).map(c => c.all)
        // More than a row can have: the rest are stacked in its last
        if (ordered.length > MAX_COLUMNS) ordered.push(ordered.splice(MAX_COLUMNS - 1).reduce((a, b) => a.concat(b)))
        if (ordered.length === 1) for (const i of ordered[0]) out.push([[i]])
        else out.push(ordered)
    }
    return out
}

// The lines a row takes in `width` px: [[column, …], …]. One, while every column has MIN_WIDTH; else as few as give each
// its own, about as many columns on each, in their order
function lines(sections, row, width, gap) {
    for (let n = 1; ; n++) {
        const out = []
        let at = 0, fits = true
        for (let i = 0; i < n; i++) {
            const size = Math.floor(row.length / n) + (i < row.length % n ? 1 : 0), line = row.slice(at, at + size)
            at += size
            out.push(line)
            const shares = line.map(c => shareOf(sections, c)), one = (width + gap) / shares.reduce((a, b) => a + b)
            if (shares.some(s => s * one - gap < MIN_WIDTH)) fits = false
        }
        if (fits || n === row.length) return out
    }
}

// Each section's place across the page, in the list's order: { x, width, row, column, line, stack }. line is the one on
// the screen, counted over the whole page, stack its place in the column. Edges are rounded from the page's left, so
// the last column ends where the page does
function slots(sections, width, gap) {
    const out = []
    let n = 0
    shape(sections).forEach((row, r) => {
        let c = 0
        for (const line of lines(sections, row, width, gap)) {
            const shares = line.map(col => shareOf(sections, col)), one = (width + gap) / shares.reduce((a, b) => a + b)
            let from = 0
            line.forEach((col, j) => {
                const x = Math.round(from * one)
                from += shares[j]
                col.forEach((i, k) => { out[i] = { x: x, width: Math.max(0, Math.round(from * one) - x - gap), row: r, column: c, line: n, stack: k } })
                c++
            })
            n++
        }
    })
    return out
}

// How far down each stands: { y: [...], height } of them all. A line starts under the tallest column of the one before.
// heights: the sections' own; leads: the room each wants over it, a line's the most of its columns' first; none on top
function tops(slots, heights, leads) {
    const y = [], order = slots.map((s, i) => i).sort((a, b) => slots[a].line - slots[b].line || slots[a].column - slots[b].column || slots[a].stack - slots[b].stack)
    let line = -1, top = 0, bottom = 0, at = 0
    for (const i of order) {
        const s = slots[i]
        if (s.line !== line) {
            line = s.line
            top = bottom + (line ? Math.max(...slots.map((o, j) => o.line === line && !o.stack ? leads[j] : 0)) : 0)
        }
        at = s.stack ? at + leads[i] : top
        y[i] = at
        at += heights[i]
        bottom = Math.max(bottom, at)
    }
    return { y: y, height: bottom }
}

// The section ⌥↑ ⌥↓ take a block into from the one at i: the one over or under it in its column, else the nearest
// column's on the next line; -1 at the page's ends
function beyond(slots, i, d) {
    const from = slots[i], near = slots.findIndex(s => s.line === from.line && s.column === from.column && s.stack === from.stack + d)
    if (near >= 0) return near
    const mid = from.x + from.width / 2
    let best = -1, off = Infinity
    slots.forEach((s, j) => {
        if (s.line !== from.line + d) return
        const o = mid < s.x ? s.x - mid : Math.max(0, mid - s.x - s.width)
        const edge = best >= 0 && slots[best].column === s.column && (d > 0 ? s.stack < slots[best].stack : s.stack > slots[best].stack)
        if (o < off || edge) { best = j; off = o }
    })
    return best
}
// The sections of the column beside the one at i, on its line: [] for none
function beside(slots, i, d) {
    const from = slots[i]
    return slots.map((s, j) => j).filter(j => slots[j].line === from.line && slots[j].column === from.column + d)
}

function at(rows, i) {
    for (let r = 0; r < rows.length; r++) for (let c = 0; c < rows[r].length; c++) {
        const k = rows[r][c].indexOf(i)
        if (k >= 0) return { r: r, c: c, k: k }
    }
    return null
}

// Whether `nighthome section put` would leave the section i where it is: { side, to } as lib/rows.py's put takes them
function still(rows, i, side, to) {
    const a = at(rows, i), b = at(rows, to), column = rows[a.r][a.c], row = rows[a.r], alone = column.length === 1
    // Over or under one with a row to itself is a row beside it
    if (rows[b.r].length === 1 && (side === "over" || side === "under")) return row.length === 1 && (a.r === b.r || a.r === b.r + (side === "over" ? -1 : 1))
    if (side === "over") return i === to || (a.r === b.r && a.c === b.c && b.k === a.k + 1)
    if (side === "under") return i === to || (a.r === b.r && a.c === b.c && b.k === a.k - 1)
    if (side === "left") return alone && a.r === b.r && (a.c === b.c || a.c === b.c - 1)
    if (side === "right") return alone && a.r === b.r && (a.c === b.c || a.c === b.c + 1)
    return alone && row.length === 1 && (a.r === b.r || a.r === b.r + (side === "above" ? -1 : 1))
}
// Whether the row of `to` has room for i as a column of its own
function roomy(rows, i, to) {
    const a = at(rows, i), b = at(rows, to)
    return rows[b.r].length < MAX_COLUMNS || (a.r === b.r && rows[a.r][a.c].length === 1)
}

// A key's step of the section i: { side, to } for `section put`; null: nowhere that way; "full": its row has all the
// columns it can. Up and down go over a neighbour in its column, out of the row at the column's end, and past the next
// row when it has its own to itself. To the side it goes into the column there and, at the next step, out of it between
// that and the one after; one with a row to itself comes beside the row over it (under it, on the first)
function step(rows, i, dx, dy) {
    const a = at(rows, i), row = rows[a.r], column = row[a.c]
    if (dy) {
        const next = column[a.k + dy]
        if (next !== undefined) return { side: dy < 0 ? "over" : "under", to: next }
        if (row.length > 1) return { side: dy < 0 ? "above" : "below", to: i }
        const other = rows[a.r + dy]
        return other ? { side: dy < 0 ? "above" : "below", to: other[0][0] } : null
    }
    const side = dx < 0 ? "left" : "right"
    if (column.length > 1) return row.length < MAX_COLUMNS ? { side: side, to: i } : row[a.c + dx] ? { side: "over", to: row[a.c + dx][0] } : "full"
    if (row[a.c + dx]) return { side: "over", to: row[a.c + dx][0] }
    if (row.length > 1) return null
    const other = rows[a.r - 1] || rows[a.r + 1]
    if (!other) return null
    return other.length < MAX_COLUMNS ? { side: side, to: other[dx < 0 ? 0 : other.length - 1][0] } : "full"
}
