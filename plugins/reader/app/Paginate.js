.pragma library

// An article's blocks into pages of columns. Every height here is a whole number of the body's line (unit), so the
// lines of a spread's two columns sit on one baseline grid and a page always breaks between two lines, never through
// one. A paragraph may run on into the next column, but leaves neither its first line alone at a column's foot nor its
// last line alone at the next one's head; a heading stays with the first lines after it; a picture moves to the next
// column whole (or shrinks to fit an empty one), and the text goes on under where it was meanwhile, so no column is left
// half empty for it (a float, as in print).
//
// The drop cap's paragraph starts only where the cap's lines fit (keep), and the next paragraph's lines beside the cap
// stay in its column, a single one at the foot too (stay).
//
// blocks: [{ split: bool, lines, lineH (split ones), height (whole ones, px), before (px), keepNext, float: bool,
//            keep, stay (lines, split ones) }]
// returns [{ cols: [[{ b, start, n, y, h }]] }]: b the block's index, start and n its lines in this piece, y its top

// firstCols: the first page's columns when a picture takes one of its (Pages.qml's beside); the others have perPage
function paginate(blocks, perPage, firstH, colH, unit, firstCols) {
    var pages = []
    var page = 0, col = 0, y = 0
    function colsOn(p) { return p === 0 && firstCols ? firstCols : perPage }
    function cap() { return page === 0 ? firstH : colH }
    function ensure() {
        while (pages.length <= page) {
            var cols = []
            for (var i = 0; i < colsOn(pages.length); i++) cols.push([])
            pages.push({ cols: cols })
        }
    }
    var floats = []        // pictures that didn't fit where they came: the next column starts with them
    function nextCol() {
        col++; y = 0
        if (col >= colsOn(page)) { col = 0; page++ }
        while (floats.length) {
            var f = floats[0]
            var fh = Math.min(f.height, cap())
            if (y > 0 && y + f.before + fh > cap()) break
            put({ b: f.index, start: 0, n: 0, h: fh }, y + (y > 0 ? f.before : 0))
            y += (y > 0 ? f.before : 0) + fh
            floats.shift()
        }
    }
    function put(piece, at) {
        ensure()
        piece.y = at
        pages[page].cols[col].push(piece)
    }
    ensure()
    if (firstH < unit * 3) page = 1          // the first page is all headline and picture
    for (var i = 0; i < blocks.length; i++) {
        var b = blocks[i]
        var before = y > 0 ? b.before : 0
        if (!b.split) {
            var h = b.height
            var need = h
            if (b.keepNext && i + 1 < blocks.length) {
                var nb = blocks[i + 1]
                need += nb.split ? Math.min(2, nb.lines) * nb.lineH + nb.before : nb.height
            }
            if (y > 0 && y + before + need > cap()) {
                if (b.float) { floats.push({ index: i, height: h, before: b.before }); continue }
                nextCol(); before = 0
            }
            if (h > cap()) h = cap()
            put({ b: i, start: 0, n: b.lines || 0, h: h }, y + before)
            y += before + h
            continue
        }
        var start = 0, left = b.lines
        var guard = 0
        while (left > 0 && guard++ < 500) {
            var room = Math.floor((cap() - y - before) / b.lineH)
            if (start === 0 && y > 0 && b.keep && room < b.keep) { nextCol(); before = 0; continue }
            var take = Math.min(room, left)
            if (take < left) {
                if (take === 1 && y > 0) take = 0
                else if (left - take === 1 && take > 1) take -= 1
            }
            if (start === 0 && b.stay) take = Math.max(take, Math.min(b.stay, room, left))
            if (take <= 0) {
                if (y === 0) take = Math.min(left, Math.max(1, room))
                else { nextCol(); before = 0; continue }
            }
            put({ b: i, start: start, n: take, h: take * b.lineH }, y + before)
            y += before + take * b.lineH
            start += take; left -= take; before = 0
            if (left > 0) nextCol()
        }
    }
    // Pictures still waiting at the end
    var tries = 0
    while (floats.length && tries++ < 50) nextCol()
    // A last page left empty by a column break at the very end
    while (pages.length > 1) {
        var lastPage = pages[pages.length - 1]
        var empty = true
        for (var c = 0; c < lastPage.cols.length; c++) if (lastPage.cols[c].length) empty = false
        if (!empty) break
        pages.pop()
    }
    return pages
}

// A height rounded up to whole lines
function snap(h, unit) { return Math.ceil(h / unit - 0.001) * unit }
