.pragma library
.import "ListEdit.js" as ListEdit
.import "MarkdownTable.js" as Table

// The Markdown editor's page (MarkdownEditor.qml, #4092): a note's Markdown as the rich text a TextEdit shows, formatted
// as it reads (headings, bold, lists, links) with every character of the file still in it, each at its own place. The
// marks (# ** [ ](url) - [ ]) stay in the text, drawn with no width and see-through, so place n in the TextEdit is place n
// in the file: the cursor, a selection and the help's changes (ListEdit.js) all count in the file's own text, and the
// file is written back as it was typed, never in Qt's own Markdown dialect.
//
// Each line of the file is a paragraph of its own (an empty line an empty one), so a line break is one place, as "\n"
// is. Besides the HTML, render() answers where the hidden marks are, for the editor's cursor and deleting
// (MarkdownDoc.qml): runs, each { from, to, kind } (kind "prefix": a line's mark, "# " or "- [ ] ", which the cursor
// never goes before; "open" and "close": an inline pair's), and spans, each pair as { a, b, c, d } (its opening mark
// a..b, its text b..c, its closing one c..d).
//
// Code blocks, tables and rules are shown as the text they are, in the code's font or dimmed: their marks are what
// they show, and a table's cells can't be laid out without moving its characters.

// The opts: raw (every mark shown, nothing formatted: the file as it is), pending (an empty pair the cursor is in, as
// ⌘B with nothing selected leaves: { at, mark }, hidden though it holds nothing yet)

function escape(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }

// A tenth of a point: Qt lays such a character out with no width at all (1 px still left a gap after a link's address)
const HIDE = "font-size:0.1pt; color:transparent"
// A line's marks with nothing after them ("# " still to be written, "- " an empty item) are kept their full size
// (see-through): with only marks of no size the line would have no height, and the cursor on it neither
const HIDE_FULL = "color:transparent"

// Where each kind of inline mark is, as regular expressions over the line with what is already taken masked out
const CODE = /`([^`\n]+)`/g
const LINK = /(!?\[)([^\]\n]*)(\]\(([^)\s]+)(?:\s+"[^"]*")?\))/g
const URL = /(^|[\s(])(https?:\/\/[^\s<]+[^\s<.,;:!?)])/g
const BOLD = /(\*\*|__)(\S(?:.*?\S)?)\1/g
const ITALIC = /(^|[^\w*_\u0001])([*_])(\S(?:.*?\S)?)\2(?![\w*_])/g
const STRIKE = /(~~)(\S(?:.*?\S)?)~~/g
const L = "A-Za-zÀ-ÖØ-öø-ɏͰ-ϿЀ-ӿ"
const TAG = new RegExp(`(^|[\\s(\\[])(#[${L}][${L}0-9_/-]*[${L}0-9_]|#[${L}])`, "g")

const HEADING = /^( {0,3}#{1,6}[ \t]+)/
const QUOTE = /^([ \t]*>[ \t]?)+/
const FENCE = /^\s*(```|~~~)/
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/

// The column an indent reaches, a tab as four (Markdown.js' columns)
function columns(indent) {
    let n = 0
    for (const ch of indent) n = ch === "\t" ? n + 4 - n % 4 : n + 1
    return n
}

// One line's inline formatting: a style for each of its characters (an object of flags, shared where alike), the
// hidden marks' runs and the pairs' spans, at base (the line's place in the file). from: where its text starts (past
// its line mark). pending: an empty pair at this line's place, kept hidden.
function inline(line, base, from, st, out, pending) {
    const n = line.length
    let mask = line.slice(0, from).replace(/./g, "\u0001") + line.slice(from)
    const take = (a, b) => { mask = mask.slice(0, a) + "\u0001".repeat(b - a) + mask.slice(b) }
    const set = (a, b, flag, value) => { for (let i = a; i < b; i++) st[i] = Object.assign({}, st[i], { [flag]: value === undefined ? true : value }) }
    const pair = (a, b, c, d) => {
        set(a, b, "hide"); set(c, d, "hide")
        out.runs.push({ from: base + a, to: base + b, kind: "open" }, { from: base + c, to: base + d, kind: "close" })
        out.spans.push({ a: base + a, b: base + b, c: base + c, d: base + d })
        take(a, b); take(c, d)
    }
    let m
    if (pending && pending.at - base >= from && pending.at - base <= n) {
        const at = pending.at - base, k = pending.mark.length
        if (line.slice(at - k, at) === pending.mark && line.slice(at, at + k) === pending.mark) {
            pair(at - k, at, at, at + k)
        }
    }
    for (CODE.lastIndex = 0; (m = CODE.exec(mask));) {
        const a = m.index, d = a + m[0].length
        pair(a, a + 1, d - 1, d)
        set(a + 1, d - 1, "code")
        take(a + 1, d - 1)              // nothing inside code is Markdown
    }
    for (LINK.lastIndex = 0; (m = LINK.exec(mask));) {
        const a = m.index, b = a + m[1].length, c = b + m[2].length, d = c + m[3].length
        // A link without a text would leave nothing to see: its address shows, as it is
        if (b === c) { set(a, d, "link", m[4]); take(a, d); continue }
        pair(a, b, c, d)
        set(b, c, "link", m[4])
    }
    for (URL.lastIndex = 0; (m = URL.exec(mask));) {
        const a = m.index + m[1].length, d = a + m[2].length
        set(a, d, "link", m[2]); take(a, d)
    }
    const emphasis = (re, flag, at) => {
        for (re.lastIndex = 0; (m = re.exec(mask));) {
            const lead = at ? m[1].length : 0
            const k = m[at + 1].length
            const a = m.index + lead, d = m.index + m[0].length
            if (mask.slice(a + k, d - k).trim() === "") continue
            pair(a, a + k, d - k, d)
            set(a + k, d - k, flag)
            re.lastIndex = d               // the closing mark opens no other pair
        }
    }
    emphasis(BOLD, "b", 0)
    emphasis(ITALIC, "i", 1)
    emphasis(STRIKE, "s", 0)
    for (TAG.lastIndex = 0; (m = TAG.exec(mask));) {
        const a = m.index + m[1].length
        set(a, a + m[2].length, "tag")
    }
}

// The HTML of a line's characters a..b, by their styles: each run of alike ones a span
function spans(line, a, b, st, c, size, full) {
    let html = ""
    let i = a
    while (i < b) {
        let j = i + 1
        while (j < b && same(st[j], st[i])) j++
        html += piece(escape(line.slice(i, j)), st[i] || {}, c, size, full)
        i = j
    }
    return html
}
function same(x, y) {
    x = x || {}; y = y || {}
    return !!x.hide === !!y.hide && !!x.b === !!y.b && !!x.i === !!y.i && !!x.s === !!y.s && !!x.code === !!y.code
        && (x.link || "") === (y.link || "") && !!x.tag === !!y.tag
}
function piece(text, s, c, size, full) {
    if (s.hide) return `<span style="${full ? HIDE_FULL : HIDE}">${text}</span>`
    let style = ""
    if (s.b) style += "font-weight:600; "
    if (s.i) style += "font-style:italic; "
    if (s.s) style += "text-decoration:line-through; "
    if (s.code) style += `font-family:'${c.mono}'; color:${c.accent}; `
    if (s.tag) style += `color:${c.primary}; `
    const span = style ? `<span style="${style}">${text}</span>` : text
    // A link is one too (an <a>, a character's place the same): ⌘ and a click opens it
    if (s.link) return `<a href="${escape(s.link).replace(/"/g, "&quot;")}" style="color:${c.primary}; text-decoration:none">${span}</a>`
    return span
}

// The whole file: { html, runs, spans }. c is the look (AppLook): its colours, fonts and fontScale
function render(md, c, opts) {
    opts = opts || {}
    const lines = md.split("\n")
    const out = { runs: [], spans: [] }
    const html = []
    const sizes = [0, 22, 19, 17, 15, 14, 14].map(n => Math.round(n * (c.fontScale || 1)))
    const P = "white-space:pre-wrap; margin-top:0px; margin-bottom:0px; "
    const para = (style, body) => body === "" ? `<p style="-qt-paragraph-type:empty; ${P}${style}"></p>`
                                               : `<p style="${P}${style}">${body}</p>`
    let base = 0, fence = false, levels = []
    for (let i = 0; i < lines.length; base += lines[i].length + 1, i++) {
        const line = lines[i]
        if (opts.raw) { html.push(para("", escape(line))); continue }
        const code = `font-family:'${c.mono}'; color:${c.accent}; background-color:${c.raised}; `
        if (fence || FENCE.test(line)) {
            const edge = FENCE.test(line)
            if (edge) fence = !fence
            html.push(para(code + (edge ? `color:${c.dim}; ` : ""), escape(line)))
            continue
        }
        if (Table.starts(lines, i)) {
            // Its rows as they are, in the code's font so the columns line up; the loop goes on from its last row
            const n = Table.length(lines, i)
            for (let k = 0; k < n; k++) html.push(para(`font-family:'${c.mono}'; color:${c.body}; `, escape(lines[i + k])))
            for (let k = 0; k < n - 1; k++) base += lines[i + k].length + 1
            i += n - 1
            continue
        }
        if (!line.trim()) { html.push(para("", escape(line))); continue }
        if (RULE.test(line)) { levels = []; html.push(para(`color:${c.faint}; `, escape(line))); continue }

        const st = new Array(line.length)
        let m, from = 0, style = "", wrap = null
        const it = ListEdit.item(line)
        if ((m = line.match(HEADING))) {
            levels = []
            from = m[1].length
            const n = m[1].trim().length
            style = `font-size:${sizes[n]}px; font-weight:600; color:${c.title}; ` + (i > 0 ? "margin-top:6px; " : "")
        } else if ((m = line.match(QUOTE))) {
            from = m[0].length
            const depth = (m[0].match(/>/g) || []).length
            style = `margin-left:${16 * depth}px; color:${c.dim}; font-style:italic; `
        } else if (it) {
            // Its level among the items above it: deeper than the last one's indent nests under it
            const col = columns(it.indent)
            while (levels.length && levels[levels.length - 1] > col) levels.pop()
            if (!levels.length || levels[levels.length - 1] < col) levels.push(col)
            from = it.content
            const ordered = /\d/.test(it.marker)
            const done = it.box !== null && it.box !== " "
            const li = it.box !== null ? ` class="${done ? "checked" : "unchecked"}"` : ""
            const tag = ordered ? "ol" : "ul"
            const start = ordered ? ` start="${parseInt(it.marker)}"` : ""
            wrap = [`<${tag}${start} style="margin-top:0px; margin-bottom:0px; -qt-list-indent:${levels.length}">`
                    + `<li${li} style="${P}${done ? `color:${c.dim}; text-decoration:line-through; ` : ""}">`, `</li></${tag}>`]
        } else if (levels.length && (m = line.match(/^([ \t]+)\S/))) {
            // A line indented under an item goes on with its text, at the item's text's place
            from = m[1].length
            style = `margin-left:${40 * levels.length}px; `
        } else levels = []

        if (from) {
            for (let k = 0; k < from; k++) st[k] = { hide: true }
            out.runs.push({ from: base, to: base + from, kind: "prefix" })
        }
        inline(line, base, from, st, out, opts.pending)
        const full = line.slice(from).trim() === ""
        const body = spans(line, 0, line.length, st, c, 0, full)
        html.push(wrap ? wrap[0] + body + wrap[1] : para(style, body))
    }
    out.html = "<html><body>" + html.join("") + "</body></html>"
    out.runs.sort((x, y) => x.from - y.from)
    return out
}
