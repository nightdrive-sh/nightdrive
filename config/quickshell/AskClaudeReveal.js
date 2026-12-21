.pragma library

// Claude's answer coming in a block at a time (#5579; word by word before, the demo's Pop of #5487).
// AskClaudeRevealer.qml keeps the time and AskClaudeAnswer.qml draws the newest blocks fading and rising in; this is
// the text's side of it, kept apart so askclaude_reveal_test.py can check it.
// A step is a block as it is drawn: a paragraph (its lines joined by soft breaks are one), a list item, a heading, a
// row of code or of a table. A line that only goes on with the paragraph above (or underlines it into a heading) is
// part of its block: drawn as a step of its own it would share the block's last line, which the copy over the text
// would draw a second time (review). The shown part is cut whole, so it is a Markdown prefix as a streamed one is, and
// AskClaudeMarkdown's ready() makes a half-done block (a code fence not yet closed) whole. Blank lines aren't steps.

// A line that starts a block of its own even right under a paragraph's line
var BLOCK = /^\s*([-*+]\s|\d+[.)]\s|#{1,6}\s|>|\||```|~~~)/
// A paragraph's underline (setext heading): part of the paragraph above
var UNDERLINE = /^\s*(=+|-{2,})\s*$/

// The ends (offsets) of the blocks in a text. While it is still being written (streaming), a line counts only once it
// has ended: a line half-written waits for the rest
function ends(md, streaming) {
    md = String(md)
    const out = []
    let at = 0, prev = "", fence = false
    while (at <= md.length) {
        const nl = md.indexOf("\n", at)
        if (nl < 0 && streaming) break
        const end = nl < 0 ? md.length : nl
        const line = md.slice(at, end)
        if (/\S/.test(line)) {
            const isFence = /^\s*(```|~~~)/.test(line)
            const joins = !fence && !isFence && /\S/.test(prev) && !BLOCK.test(prev) && !/^\s*#/.test(prev)
                          && (UNDERLINE.test(line) || !BLOCK.test(line)) && out.length > 0
            const trimmed = end - (line.length - line.replace(/\s+$/, "").length)
            if (joins) out[out.length - 1] = trimmed
            else out.push(trimmed)
            if (isFence) fence = !fence
        }
        prev = line
        if (nl < 0) break
        at = nl + 1
    }
    return out
}

// The blocks with something in them
function count(md, streaming) { return ends(md, streaming).length }

// The text up to the end of its n-th block, with nothing after it
function cut(md, n) {
    md = String(md)
    if (n <= 0) return ""
    const e = ends(md, false)
    return e.length ? md.slice(0, e[Math.min(n, e.length) - 1]) : ""
}
