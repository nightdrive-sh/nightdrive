.pragma library

// The front page's pages: each is a grid of cells cut into slots by templates. A window up to a size has one block:
// 4 × 3 cells (WIDE) in a wide window, 2 × 3 (NARROW) in a narrow one. A bigger one doesn't get bigger cells but more
// of them (Front.qml caps a cell's size): blocks two columns wide beside the lead's block (NARROW, three rows) and
// bands of them across the page under it (BLOCKS, one to three rows), so the lead stays the page's biggest story and a
// big window holds more stories (#5419). For every block the template is chosen that the next stories fit best: the
// biggest slot to the most important story with a picture, a portrait picture to a tall slot, a story without one to a
// slot that suits type, and never the same template twice running in the same place. Stories keep their order
// roughly: one is passed over only when a later one fits the slot much better, and it comes in the next block.

// [x, y, w, h] in cells, the biggest first
var WIDE = [
    [[0, 0, 2, 3], [2, 0, 2, 1], [2, 1, 1, 2], [3, 1, 1, 2]],                  // lead on the left
    [[0, 0, 3, 2], [3, 0, 1, 2], [0, 2, 2, 1], [2, 2, 2, 1]],                  // lead across the top
    [[0, 0, 2, 2], [2, 0, 2, 2], [0, 2, 1, 1], [1, 2, 1, 1], [2, 2, 2, 1]],    // two leads
    [[2, 0, 2, 2], [0, 0, 1, 3], [1, 0, 1, 3], [2, 2, 2, 1]],                  // tall columns
    [[1, 0, 2, 2], [0, 0, 1, 2], [0, 2, 2, 1], [2, 2, 2, 1], [3, 0, 1, 1], [3, 1, 1, 1]],   // mosaic
    [[2, 1, 2, 2], [0, 0, 2, 1], [2, 0, 2, 1], [0, 1, 1, 2], [1, 1, 1, 2]],    // a row of two over three
    [[2, 0, 2, 3], [0, 0, 2, 1], [0, 1, 1, 2], [1, 1, 1, 2]]                   // lead on the right
]
var NARROW = [
    [[0, 0, 2, 2], [0, 2, 1, 1], [1, 2, 1, 1]],
    [[0, 0, 2, 1], [0, 1, 1, 2], [1, 1, 1, 2]],
    [[0, 0, 1, 2], [1, 0, 1, 1], [1, 1, 1, 1], [0, 2, 2, 1]],
    [[0, 0, 2, 1], [0, 1, 2, 1], [0, 2, 1, 1], [1, 2, 1, 1]]
]
// A low window's page (#5583): under three rows of a usable height a row across the block (a side card) is too
// cramped for its feed's name and headline, so the page is two rows, each block two stories side by side
var SHORT = [
    [[0, 0, 1, 2], [1, 0, 1, 2]]
]
// The blocks two columns wide that fill the rows under the lead's block, by their height in rows (three: NARROW's)
var BLOCKS = {
    1: [[[0, 0, 2, 1]], [[0, 0, 1, 1], [1, 0, 1, 1]]],
    2: [[[0, 0, 1, 2], [1, 0, 1, 1], [1, 1, 1, 1]], [[0, 0, 2, 1], [0, 1, 1, 1], [1, 1, 1, 1]],
        [[0, 0, 1, 2], [1, 0, 1, 2]], [[1, 0, 1, 2], [0, 0, 1, 1], [0, 1, 1, 1]]],
    3: NARROW
}

// The rows under the lead's three cut into bands of one to most (three, or two): four as two and two, not a band of one
// under three
function bands(n, most) {
    var out = []
    while (n > 0) { var h = n === 4 || most < 3 ? Math.min(2, n) : Math.min(3, n); out.push(h); n -= h }
    return out
}

// The blocks of a page cols × rows cells: [{ x, y, tpls, key }], the lead's first, then those beside it, then the bands
// under it row by row. key names the place for variety (the same template not twice running there)
function plan(cols, rows) {
    if (rows < 3) {
        var low = []
        for (var sx = 0; sx + 2 <= cols; sx += 2) low.push({ x: sx, y: 0, tpls: SHORT, key: "short" })
        return low
    }
    var lead = cols >= 4 ? 4 : 2
    var out = [{ x: 0, y: 0, tpls: cols >= 4 ? WIDE : NARROW, key: "lead" }]
    for (var x = lead; x + 2 <= cols; x += 2) out.push({ x: x, y: 0, tpls: NARROW, key: "3" })
    var y = 3
    // A narrow page's lead may be only two cells, a row across it: no band of three under it, whose 2 × 2 would outgrow it
    var bs = bands(rows - 3, cols >= 4 ? 3 : 2)
    for (var b = 0; b < bs.length; b++) {
        for (x = 0; x + 2 <= cols; x += 2) out.push({ x: x, y: y, tpls: BLOCKS[bs[b]], key: String(bs[b]) })
        y += bs[b]
    }
    return out
}

// How a story shows in a slot: cover (the picture fills it, the headline over it), side (picture on the left half),
// top (picture above the text), or text. Returns [style, the picture's aspect the slot gives it].
function style(slot, story, cellAspect) {
    var a = slot[2] / slot[3] * cellAspect
    var img = story.image
    if (!img || !img.w || !img.h) return ["text", 0]
    var r = img.w / img.h
    var area = slot[2] * slot[3]
    if (area >= 4 || (slot[3] > slot[2] && r < 0.95)) return ["cover", a]
    if (slot[2] > slot[3]) return ["side", a / 2]
    return ["top", a / (slot[3] > slot[2] ? 0.42 : 0.52)]
}

function cost(slot, story, cellAspect, rank) {
    var st = style(slot, story, cellAspect)
    var area = slot[2] * slot[3]
    var c = 0
    if (st[0] === "text") {
        // A story without a picture can lead in big type, but a picture paper leads with pictures
        c += area >= 4 ? 2.8 : area >= 2 ? 0.5 : 0
        if ((story.title || "").length > 90 && area === 1) c += 0.6
    } else {
        var r = story.image.w / story.image.h
        c += 0.9 * Math.abs(Math.log(r / st[1]))                     // how much of the picture is cut off
        if (Math.min(story.image.w, story.image.h) < 400 && area >= 4) c += 1.2   // too small to fill a lead
    }
    return c + 0.45 * rank                                            // keep the order where it costs little
}

// Fills one template from the queue (indexes into stories); returns { cost, slots, used }
function fill(tpl, queue, stories, cellAspect) {
    var window = queue.slice(0, tpl.length + 3)
    var used = []
    var slots = []
    var total = 0
    for (var i = 0; i < tpl.length; i++) {
        var best = -1, bestC = 1e9
        for (var j = 0; j < window.length; j++) {
            if (used.indexOf(window[j]) >= 0) continue
            var c = cost(tpl[i], stories[window[j]], cellAspect, j)
            if (c < bestC) { bestC = c; best = window[j] }
        }
        if (best < 0) break
        used.push(best)
        total += bestC
        var st = style(tpl[i], stories[best], cellAspect)[0]
        slots.push({ x: tpl[i][0], y: tpl[i][1], w: tpl[i][2], h: tpl[i][3], story: best, style: st })
    }
    return { cost: total / Math.max(1, slots.length), slots: slots, used: used }
}

// stories: [{ title, image: { w, h } | null }] in the order they should come; cols: 2, 4 or more (even); cellAspect: a
// cell's width / height in pixels; rows: 3 or more, or 2 for a low window (SHORT). Returns
// [{ slots: [{ x, y, w, h, story, style, block }], template }] (template: the lead block's).
function pages(stories, cols, cellAspect, rows) {
    cols = cols >= 4 ? cols - cols % 2 : 2
    rows = Math.floor(rows || 3)
    rows = rows === 2 ? 2 : Math.max(3, rows)
    // Before the window has its size the cells have none: any shape will do until it has
    if (!(cellAspect > 0.1 && cellAspect < 10)) cellAspect = 1
    var blocks = plan(cols, rows)
    var queue = []
    for (var i = 0; i < stories.length; i++) queue.push(i)
    var out = []
    var last = {}                                   // the template last used at each kind of place
    while (queue.length) {
        var slots = [], lead = -1
        for (var b = 0; b < blocks.length && queue.length; b++) {
            var blk = blocks[b], tpls = blk.tpls
            var fewest = 1e9
            for (var m = 0; m < tpls.length; m++) fewest = Math.min(fewest, tpls[m].length)
            var best = null, bestT = -1
            for (var t = 0; t < tpls.length; t++) {
                if (tpls[t].length > queue.length && queue.length >= fewest) continue
                var f = fill(tpls[t], queue, stories, cellAspect)
                // Variety: the template used here before costs more, and one that leaves a slot empty much more
                var c = f.cost + (t === last[blk.key] ? 1.5 : 0) + (tpls[t].length - f.slots.length) * 3
                if (!best || c < best.cost) { best = { cost: c, fill: f }; bestT = t }
            }
            if (!best || !best.fill.used.length) break      // can't happen, but never loop for ever
            for (var s = 0; s < best.fill.slots.length; s++) {
                var sl = best.fill.slots[s]
                sl.x += blk.x; sl.y += blk.y; sl.block = b
                slots.push(sl)
            }
            last[blk.key] = bestT
            if (b === 0) lead = bestT
            queue = queue.filter(function (q) { return best.fill.used.indexOf(q) < 0 })
        }
        if (!slots.length) break
        out.push({ slots: slots, template: lead })
    }
    return out
}

// The stories of a page in reading order: block by block as plan() lays them out (the lead's, those beside it,
// the bands under it), and within a block by column, then row
function order(slots) {
    return slots.slice().sort(function (a, b) { return (a.block || 0) - (b.block || 0) || a.x - b.x || a.y - b.y })
                .map(function (s) { return s.story })
}

// The page a story is on
function pageOf(pagesList, story) {
    for (var p = 0; p < pagesList.length; p++)
        for (var s = 0; s < pagesList[p].slots.length; s++)
            if (pagesList[p].slots[s].story === story) return p
    return 0
}

// How much two spans [a, a + al) and [b, b + bl) share
function overlap(a, al, b, bl) { return Math.max(0, Math.min(a + al, b + bl) - Math.max(a, b)) }

// The story the keys go to from story on a page, by where the slots are, not their order: dir is "left", "right", "up"
// or "down". Of the slots beyond the current one's edge that way, one beside it (sharing rows or columns) first, then
// the nearest, then the one lined up with its top or left edge (from a lead the story at its top right, as one reads).
// -1 at the page's edge.
function neighbour(slots, story, dir) {
    var cur = null
    for (var i = 0; i < slots.length; i++) if (slots[i].story === story) cur = slots[i]
    if (!cur) return -1
    var across = dir === "left" || dir === "right"
    var best = -1, bestKey = null
    for (var j = 0; j < slots.length; j++) {
        var s = slots[j]
        if (s === cur) continue
        var gap = dir === "right" ? s.x - (cur.x + cur.w) : dir === "left" ? cur.x - (s.x + s.w)
                : dir === "down" ? s.y - (cur.y + cur.h) : cur.y - (s.y + s.h)
        if (gap < 0) continue
        var shared = across ? overlap(s.y, s.h, cur.y, cur.h) : overlap(s.x, s.w, cur.x, cur.w)
        var align = across ? Math.abs(s.y - cur.y) : Math.abs(s.x - cur.x)
        var key = [shared > 0 ? 0 : 1, gap, align]
        if (!bestKey || less(key, bestKey)) { bestKey = key; best = s.story }
    }
    return best
}
function less(a, b) {
    for (var i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] < b[i]
    return false
}

// Coming onto a page from its side ("left": in at its left edge, from the page before; "top" and "bottom" as well,
// #6102), the slot at that edge that shares the most rows (columns) with from (the slot left on the other page), then
// the nearest to it (a last page's top row may not reach under it), the top (left) one of equals
function edge(slots, side, from) {
    var best = -1, bestKey = null
    for (var i = 0; i < slots.length; i++) {
        var s = slots[i]
        var upright = side === "top" || side === "bottom"
        var at = side === "left" ? s.x : side === "right" ? -(s.x + s.w) : side === "top" ? s.y : -(s.y + s.h)
        var pos = upright ? s.x : s.y, size = upright ? s.w : s.h
        var a = from ? (upright ? from.x : from.y) : 0, len = from ? (upright ? from.w : from.h) : 0
        var key = [at, -overlap(pos, size, a, len), Math.max(0, pos - (a + len), a - (pos + size)), pos]
        if (!bestKey || less(key, bestKey)) { bestKey = key; best = s.story }
    }
    return best
}

// The slot a story has on its page, or null
function slotOf(slots, story) {
    for (var i = 0; i < slots.length; i++) if (slots[i].story === story) return slots[i]
    return null
}
