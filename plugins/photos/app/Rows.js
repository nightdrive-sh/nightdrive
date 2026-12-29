.pragma library
// Where each photo and heading of the timeline goes, for a list of photos (newest first), a width and a size step: the
// web demo's rows (docs/demos/photos/layout.js, #5720), each photo in its own shape. Nothing is drawn here (PhotoGrid
// does). prepare() goes through the list once, and
// flow() lays it out. A layout is { tiles, heads, bands, months, at, height, size, days }: a band is a strip of the page with the
// first and last of its tiles and headings, which both go on in order, so what is in sight is found among some hundreds
// of bands instead of among thousands of tiles. Pure functions on plain values: rows_test.py runs them in node.

// The sizes, the smallest first (the rows' height, px), and what gets a heading in each: the same photos only ever get
// smaller, and the headings go from days to months to years
const STEPS = [{ size: 22, head: 4 }, { size: 44, head: 7 }, { size: 78, head: 7 }, { size: 128, head: 10 },
               { size: 190, head: 10 }, { size: 280, head: 10 }, { size: 420, head: 10 }]
const START = 4
const DAY = 10, MONTH = 7               // so many letters of a photo's time, 2026-12-22T14:03:11, are its day, its month
const NARROWEST = 118                   // a day's heading needs this, however narrow its photos
const BETWEEN = 26                      // the days that share a row

// Each photo's number by its path, with a Map's get and has. Not a Map: Qt's goes through its keys one by one, and a library
// of 60,000 took five seconds to put in one, with the window standing still (#6228)
function numbers(photos) {
    const of = Object.create(null)
    for (let i = 0; i < photos.length; i++) of[photos[i].file] = i
    return { get: file => of[file], has: file => of[file] !== undefined }
}

const NONE = { tiles: [], heads: [], bands: [], months: [], at: numbers([]), height: 0, size: 0, days: true }

// Width over height. One not read yet is taken for a camera's; a panorama's or a long screenshot's tile is cropped
// rather than a line across the page or down it
function shape(p) { return p.width && p.height ? Math.max(0.4, Math.min(4, p.width / p.height)) : 4 / 3 }

function gapOf(size) { return size < 60 ? 2 : size < 100 ? 3 : 6 }

function groups(photos, keyOf) {
    const out = []
    let key = null
    for (let i = 0; i < photos.length; i++) {
        const k = keyOf(photos[i])
        if (k !== key) { key = k; out.push({ key: k, first: i, count: 0 }) }
        out[out.length - 1].count++
    }
    return out
}

// What of the photos doesn't change with the width or the size, once for each list of them: flow() then goes through a
// library of 50,000 in a tenth of a second, as a window's edge is dragged
function prepare(photos) {
    const at = numbers(photos), shapes = new Array(photos.length), by = {}
    for (let i = 0; i < photos.length; i++) shapes[i] = shape(photos[i])
    // The Trash's photos (`left`: the days until each goes) are under those at every size, and in no months
    const trash = photos.length > 0 && photos[0].left !== undefined
    for (const letters of [4, MONTH, DAY]) by[letters] = groups(photos, trash ? p => "left:" + p.left : p => p.taken.slice(0, letters))
    if (trash) by[MONTH] = []
    return { photos: photos, at: at, shapes: shapes, by: by, trash: trash }
}

function flow(list, width, step, compact) {
    const photos = list.photos, shapes = list.shapes
    if (!photos.length || width < 1) return NONE
    const H = STEPS[step].size, letters = list.trash ? DAY : STEPS[step].head, days = letters === DAY, gap = gapOf(H)
    const tiles = [], heads = [], bands = [], months = list.by[MONTH]
    const top = compact ? 40 : 46               // a month's or a year's heading, with the room under it
    let x = 0, band = null, month = "", m = -1

    // A row of the photos from a to b (not itself), scaled to fill the width; the last one only when nearly full, and
    // then no other day fits beside it. One beside another day stays as it is
    function row(a, b, sum, y, last) {
        const inner = sum - gap * (b - a), room = width - gap * (b - a - 1)
        const k = x > 0 || last && inner < room * 0.7 ? 1 : room / inner, h = H * k
        if (k !== 1) band.open = false
        for (let i = a, tx = x; i < b; i++) {
            const w = shapes[i] * h
            tiles.push({ p: photos[i], x: tx, y: y, w: w, h: h })
            tx += w + gap
        }
        return h
    }

    for (const g of list.by[letters]) {
        const isNew = days && !list.trash && g.key.slice(0, MONTH) !== month, end = g.first + g.count
        month = g.key.slice(0, MONTH)
        let natural = -gap
        for (let i = g.first; i < end; i++) natural += shapes[i] * H + gap
        const need = Math.max(natural, NARROWEST)
        // Days of a few photos share a row, side by side: a heading and a row each left the page empty
        if (!(band && band.open && days && !isNew && x + need <= width)) {
            x = 0
            band = { y: band ? band.y + band.h + (days ? 18 : 14) : 0, h: 0, open: natural <= width, top: isNew ? top : 0,
                     first: tiles.length, last: 0, firstHead: heads.length, lastHead: 0 }
            bands.push(band)
            if (isNew) heads.push({ x: 0, y: band.y, w: width, big: true, key: month, count: months[++m].count })
        }
        let y = band.y + band.top
        heads.push({ x: x, y: y, w: days ? need : width, big: !days, key: g.key, count: g.count })
        y += days ? 28 : top - 8
        // A group's rows share its photos evenly, a little larger or smaller, so none is left alone on the last
        const rows = Math.max(1, Math.round(natural / width)), share = natural / rows
        let from = g.first, sum = 0, whole = 0, done = 0
        for (let i = g.first; i < end; i++) {
            const w = shapes[i] * H + gap
            if (i > from && done < rows - 1 && whole + w / 2 > share * (done + 1)) {
                y += row(from, i, sum, y, false) + gap
                from = i; sum = 0; done++
            }
            sum += w; whole += w
        }
        y += row(from, end, sum, y, true)
        band.h = Math.max(band.h, y - band.y)
        band.last = tiles.length - 1
        band.lastHead = heads.length - 1
        x += need + BETWEEN
    }
    return { tiles: tiles, heads: heads, bands: bands, at: list.at, height: band.y + band.h + 24, size: H, days: days,
             months: months.map(q => ({ key: q.key, count: q.count, y: tiles[q.first].y,
                                        p: photos[q.first + (q.count >> 1)] })) }
}

// The first band that ends below y: bands.length when none does
function bandAt(lay, y) {
    let lo = 0, hi = lay.bands.length
    while (lo < hi) {
        const mid = lo + hi >> 1
        if (lay.bands[mid].y + lay.bands[mid].h < y) lo = mid + 1; else hi = mid
    }
    return lo
}

// The tiles and headings of the bands between y0 and y1: { first, last, firstHead, lastHead }, last < first for none.
// A band of a year's photos is far higher than the window: its tiles, in order down the page, are gone through by halves
function within(lay, y0, y1) {
    const from = bandAt(lay, y0)
    let to = from
    while (to < lay.bands.length && lay.bands[to].y <= y1) to++
    if (from === to) return { first: 0, last: -1, firstHead: 0, lastHead: -1 }
    const a = lay.bands[from], b = lay.bands[to - 1]
    return { first: a.open ? a.first : lowest(lay.tiles, a.first, a.last, t => t.y + t.h >= y0),
             last: b.open ? b.last : lowest(lay.tiles, b.first, b.last + 1, t => t.y > y1) - 1,
             firstHead: a.firstHead, lastHead: b.lastHead }
}
function lowest(tiles, lo, hi, is) {
    while (lo < hi) { const mid = lo + hi >> 1; if (is(tiles[mid])) hi = mid; else lo = mid + 1 }
    return lo
}

// The tile at a place of the page, -1 for none
function hit(lay, x, y) {
    const r = within(lay, y, y)
    for (let i = r.first; i <= r.last; i++) {
        const t = lay.tiles[i]
        if (x >= t.x && x < t.x + t.w && y >= t.y && y < t.y + t.h) return i
    }
    return -1
}
// The one there or the nearest within reach px, else the first
function near(lay, x, y, reach) {
    const r = within(lay, y - reach, y + reach)
    let best = 0, least = Infinity
    for (let i = r.first; i <= r.last; i++) {
        const t = lay.tiles[i]
        const d = Math.hypot(Math.max(t.x - x, 0, x - t.x - t.w), Math.max(t.y - y, 0, y - t.y - t.h))
        if (d < least) { least = d; best = i }
    }
    return best
}

// From tile i a row down (d 1) or up (-1): the nearest there to its middle; i itself at the page's end
function beside(lay, i, d) {
    const t = lay.tiles[i], middle = t.x + t.w / 2
    let best = i, row = null, least = Infinity
    for (let j = i + d; j >= 0 && j < lay.tiles.length; j += d) {
        const q = lay.tiles[j]
        if (d > 0 ? q.y < t.y + t.h - 1 : q.y + q.h > t.y + 1) continue
        if (row === null) row = q.y; else if (Math.abs(q.y - row) > 1) break
        const off = Math.abs(q.x + q.w / 2 - middle)
        if (off < least) { least = off; best = j }
    }
    return best
}

// The month whose photos are at y of the page (an index in lay.months, -1 without any). Months that share a row begin at
// one y: the first of them
function monthAt(lay, y) {
    const m = lay.months
    if (!m.length) return -1
    let lo = 0, hi = m.length - 1
    while (lo < hi) { const mid = lo + hi + 1 >> 1; if (m[mid].y <= y) lo = mid; else hi = mid - 1 }
    while (lo > 0 && m[lo - 1].y === m[lo].y) lo--
    return lo
}
