.pragma library

// How an article's blocks follow one another, the same in pages (Pages.qml) and in the list's scrolled pane
// (ArticleScroll.qml): the space before a block and which paragraph's first line is indented.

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
// A line's space (unit) before a heading, a quote, a picture, code, and where a list starts or ends
function before(blocks, i, unit) {
    var k = blocks[i].t, prev = prevKind(blocks, i)
    if (k === "h" || k === "q" || k === "img" || k === "pre") return unit
    if (prev === "q" || prev === "pre") return unit
    if ((k === "li") !== (prev === "li")) return unit
    return 0
}
