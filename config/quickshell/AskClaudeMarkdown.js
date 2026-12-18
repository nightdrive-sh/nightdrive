.pragma library
.import "kit/Markdown.js" as Markdown
.import "kit/LineHeight.js" as LineHeight

// Claude's answer in Ask Claude's conversation (AskClaudeThread.qml) as formatted text, by the kit's Markdown.js (as Notes
// and Inbox show theirs) rather than Qt's MarkdownText, which colours links its own blue and passes HTML through.
// While the answer is still being written (live), its last line is often half-done Markdown: "**Fil" would show its
// stars until "**" closes it, and then jump to bold. ready() makes such a tail what it will be, so nothing flickers.

// Theme's colours as Markdown.js wants them (c: Theme), with headings a step or two over the answer's size (px), not
// a note's big titles, code blocks on the card colour, and no #tag links (they open a note's tag in Notes)
function look(c, size) {
    return {
        primary: c.primary, accent: c.accent, line: c.border, dim: c.dim, title: c.title, code: c.card, mono: c.mono,
        headings: [0, size + 3, size + 2, size + 1, size, size, size], tags: false
    }
}

// The last line's open marks closed and its half-typed starts left out. Inside a code block that is still open, nothing:
// Markdown.js shows an unclosed block as code to the end.
function ready(md) {
    const lines = md.replace(/\s+$/, "").split("\n")
    const fences = lines.filter(l => /^\s*(```|~~~)/.test(l)).length
    if (fences % 2) {
        // Its closing fence half-typed ("``"): left out until it closes the block
        if (/^\s*(`{1,2}|~{1,2})\s*$/.test(lines[lines.length - 1])) lines.pop()
        return lines.join("\n")
    }
    let last = lines.pop()
    // Only a mark so far ("#", "-", "1.", "``"): the line comes once its text does
    if (/^\s*(#{1,6}|[-*+]|\d+[.)]?|`{1,2}|~{1,2}|>)\s*$/.test(last)) last = ""
    // A mark just opened, its text still to come ("see **"): it comes with its text
    last = last.replace(/(^|\s)[*_`~]+$/, "$1")
    // A link whose address is still coming: its text alone until then
    last = last.replace(/\[([^\]]*)(\]\([^)]*)?$/, "$1")
    // An open `code`, then **bold**, then *italic* or _italic_, each closed where the line ends. The list's own
    // marker ("* item") and code's insides don't count.
    if ((last.match(/`/g) || []).length % 2) last += "`"
    const plain = last.replace(/`[^`]*`/g, "").replace(/^\s*[-*+]\s+/, "")
    if ((plain.match(/\*\*/g) || []).length % 2) last += "**"
    const single = plain.replace(/\*\*/g, "")
    if ((single.match(/\*/g) || []).length % 2) last += "*"
    else if ((single.match(/(^|\W)_|_(?=\W|$)/g) || []).length % 2) last += "_"
    lines.push(last)
    return lines.join("\n")
}

// The lines' height of Claude's words: a little air between a paragraph's lines (#4503), as Tasks' thread has (kit's
// ClaudeReply); the gaps between paragraphs grow a little with it.
var LINE_HEIGHT = 1.3

// The HTML for a TextEdit's RichText; live: the answer is still coming. A code block's long line wraps (pre-wrap) rather
// than running out of the card, which is as narrow as the screen on a small one (#3274); a note's blocks stay as they are.
// TextEdit has no lineHeight: it goes into each paragraph's, item's and cell's style (LineHeight.js, as AppText's).
function html(md, c, size, live) {
    const shown = look(c, size)
    // A bare address ("phoronix.com") is a link too, as a whole https:// one is (#5398)
    const out = Markdown.domainLinks(Markdown.html(live ? ready(md) : md, shown), shown).replace(/<pre style="/g, '<pre style="white-space:pre-wrap; ')
    return LineHeight.styled(out, LINE_HEIGHT)
}
