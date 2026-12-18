.pragma library

// How an article's blocks follow one another, the same in pages (Pages.qml) and in the list's scrolled pane
// (ArticleScroll.qml): the space before a block, which paragraph's first line is indented, and what goes beside the
// drop cap.

var CAP_LINES = 3       // the drop cap's height in lines (BlockText.qml)

// The block before, past pictures: a picture may float to the next column (Paginate.js), so the text runs on as if
// it weren't there
function prevKind(blocks, i) {
    var j = i - 1
    while (j >= 0 && blocks[j].t === "img") j--
    return j >= 0 ? blocks[j].t : ""
}
// A paragraph after a paragraph, as in print; not the one with the drop cap (capBlock, -1 for none). Pages
// paginated for the blocks before may ask for one that is gone, until the new ones are paginated
function indented(blocks, i, capBlock) {
    return i > 0 && !!blocks[i] && blocks[i].t === "p" && prevKind(blocks, i) === "p" && i !== capBlock
}
// A line's space (unit) before a heading, a quote, a picture, code, and where a list starts or ends; none right
// under a heading, which has its own space (headH): a list or a quote it opens follows it as a paragraph does (#5438)
function before(blocks, i, unit) {
    var k = blocks[i].t, prev = prevKind(blocks, i)
    if (prev === "h" && k !== "h") return 0
    if (k === "h" || k === "q" || k === "img" || k === "pre") return unit
    if (prev === "q" || prev === "pre") return unit
    if ((k === "li") !== (prev === "li")) return unit
    return 0
}
// A heading's height in the column: its lines (textH) rounded to the body's lines (unit) and a line of air, so the text
// after it stays on the line grid (a heading's line is a little taller than the body's: rounding, not ceiling)
function headH(textH, unit) {
    return (Math.max(1, Math.round(textH / unit)) + 1) * unit
}
// And it is drawn a third of a line lower in it: some 30 px at the usual size between its ink and the next line's, 10
// less than at its top, and the more above it, so it reads as the next paragraph's (#5438). On the grid the space above and
// under it can only move a line at a time, so what goes from under it comes above it. The pages and the scrolled pane
// give it the same
function headDrop(unit) {
    return Math.round(unit / 3)
}
// Beside the drop cap when its paragraph is shorter than the cap (capLinesSet: the lines it is set in, beside it):
// the next paragraph runs on around the cap, as in print, its first `lines` lines beside it (and padded to them, if
// it is shorter still); a heading, quote, list or picture can't, so the cap's paragraph is padded to the cap's height
// and they start under it (#5410). Returns { pad: the cap paragraph's lines at least, wrap: the paragraph beside the
// cap (-1 for none), lines: its lines beside the cap }
function capFlow(blocks, capBlock, capLinesSet) {
    var none = { pad: 0, wrap: -1, lines: 0 }
    if (capBlock < 0 || !blocks[capBlock]) return none
    var room = CAP_LINES - Math.max(1, capLinesSet)
    if (room <= 0) return none
    var next = blocks[capBlock + 1]
    if (next && next.t === "p") return { pad: 0, wrap: capBlock + 1, lines: room }
    return { pad: CAP_LINES, wrap: -1, lines: 0 }
}
