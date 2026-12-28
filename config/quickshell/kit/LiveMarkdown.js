.pragma library
.import "ListEdit.js" as ListEdit
.import "MarkdownTable.js" as Table
.import "MarkdownSyntax.js" as Syntax
.import "TaskNumber.js" as TaskNumber
.import "WebAddress.js" as WebAddress

// The Markdown editor's page (MarkdownEditor.qml, #4092): a note's Markdown as the rich text a TextEdit shows, formatted
// as it reads (headings, bold, lists, links) with every character of the file still in it, each at its own place. The
// marks (# ** [ ](url) - [ ]) stay in the text, drawn with no width and see-through, so place n in the TextEdit is place n
// in the file: the cursor, a selection and the help's changes (ListEdit.js) all count in the file's own text, and the
// file is written back as it was typed, never in Qt's own Markdown dialect.
//
// Each line of the file is a paragraph of its own (an empty line an empty one), so a line break is one place, as "\n"
// is. Laid out as Notes' reading view lays the note out (the same line height, room between blocks, headings, lists),
// so a note doesn't move as it goes from reading to writing. Besides the HTML, render() answers where the hidden marks are, for the editor's cursor and deleting
// (MarkdownDoc.qml): runs, each { from, to, kind } (kind "prefix": a line's mark, "# " or "- [ ] ", which the cursor
// never goes before; "open" and "close": an inline pair's), and spans, each pair as { a, b, c, d } (its opening mark
// a..b, its text b..c, its closing one c..d), and atoms, each { from, to, src, url }: a picture (![alt](path), #4141),
// whose "!" is drawn as the picture, one character as Qt's <img> is, and the rest hidden, so the cursor and the keys
// take it as one character (MarkdownMarks.js).
//
// A table (#5263) can't be laid out in the text without moving its characters, so with opts.table it is drawn as a
// picture is: its first character room as big as the table (a see-through <img>), the rest of its lines hidden with no
// room, and the app draws the table over that room (MarkdownTables.qml). With the cursor on one of its lines it is the
// text it is, in the code's font, to be written in; so are rules and comment lines (dimmed). A code block's fences take
// no room but on the cursor's line, as blank lines.

// The opts: raw (every mark shown, nothing formatted: the file as it is), pending (an empty pair the cursor is in, as
// ⌘B with nothing selected leaves: { at, mark }, hidden though it holds nothing yet), words (a search's, lower case:
// marked where they are, as Markdown.mark marks them in reading), tags (each #tag a link "tag:NAME", for the app's
// click: Notes picks its notes), image ({ url, size }: a picture's path as the file has it to the address it is
// read from, "" for one not shown; and its size as it is drawn, [w, h], the room left for it, null for one that
// can't be read; a picture not shown, or without opts.image, is a link), hideComments (a comment line see-through but
// on the cursor's), table ({ size }: a table's lines to its size as drawn, [w, h], or null to show it as text)

function escape(s) { return Syntax.escape(s) }

// A tenth of a point: Qt lays such a character out with no width at all (1 px still left a gap after a link's address)
const HIDE = "font-size:0.1pt; color:transparent"
// A line's marks with nothing after them ("# " still to be written, "- " an empty item) are kept their full size
// (see-through): with only marks of no size the line would have no height, and the cursor on it neither
const HIDE_FULL = "color:transparent"
// A see-through pixel: a picture's room in the text
const BLANK = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg=="

// Where each kind of inline mark is, as regular expressions over the line with what is already taken masked out
const CODE = /`([^`\n]+)`/g
const IMAGE = /!\[([^\]\n]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g
const LINK = /(!?\[)([^\]\n]*)(\]\(([^)\s]+)(?:\s+"[^"]*")?\))/g
const ANGLED = WebAddress.ANGLED       // <https://…>, its brackets in sight
const BOLD = /(\*\*|__)(\S(?:.*?\S)?)\1/g
const ITALIC = /(^|[^\w*_\u0001])([*_])(\S(?:.*?\S)?)\2(?![\w*_])/g
const STRIKE = /(~~)(\S(?:.*?\S)?)~~/g
const L = Syntax.L
const TAG = new RegExp(`(^|[\\s(\\[])(#[${L}][${L}0-9_/-]*[${L}0-9_]|#[${L}])`, "g")
const NUMBER = TaskNumber.PATTERN       // opts.numbers: a task's number, as Tasks' conversation links it

const HEADING = Syntax.HEADING
const QUOTE = Syntax.QUOTE
const FENCE = Syntax.FENCE
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/
const COMMENT = /^\s*<!--.*-->\s*$/
const COMMENT_ROOM = 12    // px: room under a hidden comment (opts.hideComments), for the app's marks over it

function columns(indent) { return Syntax.columns(indent) }

// One line's inline formatting: a style for each of its characters (an object of flags, shared where alike), the
// hidden marks' runs and the pairs' spans, at base (the line's place in the file). from: where its text starts (past
// its line mark). pending: an empty pair at this line's place, kept hidden.
function inline(line, base, from, st, out, pending, image) {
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
    // A picture: its "!" drawn as it, the rest of its Markdown hidden, the whole one atom for the keys
    if (image) for (IMAGE.lastIndex = 0; (m = IMAGE.exec(mask));) {
        const url = image.url(m[2])
        const size = url ? image.size(url) : null
        if (!size) continue                 // not a file here, or not one to read: its link shows
        const a = m.index, d = a + m[0].length
        set(a, a + 1, "img", size)
        set(a + 1, d, "hide")
        out.atoms.push({ from: base + a, to: base + d, src: m[2], url: url })
        take(a, d)
    }
    for (LINK.lastIndex = 0; (m = LINK.exec(mask));) {
        const a = m.index, b = a + m[1].length, c = b + m[2].length, d = c + m[3].length
        // A link without a text would leave nothing to see: its address shows, as it is
        if (b === c) { set(a, d, "link", m[4]); take(a, d); continue }
        pair(a, b, c, d)
        set(b, c, "link", m[4])
    }
    // An address in a link's text is that link's (Markdown.js too), its _ and * no marks either
    const address = (a, d) => { if (!(st[a] && st[a].link)) set(a, d, "link", line.slice(a, d)); take(a, d) }
    // The brackets of <https://…> aren't hidden: the cursor stops before a hidden closing mark (MarkdownMarks.settle), so
    // what is typed after the address would go into it
    for (ANGLED.lastIndex = 0; (m = ANGLED.exec(mask));) {
        address(m.index + 1, m.index + m[0].length - 1)
    }
    let at = 0
    WebAddress.split(mask, false).forEach((part, i) => {
        if (i % 2) address(at, at + part.length)
        at += part.length
    })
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
        set(a, a + m[2].length, "tag", m[2])
    }
}

// The search's words, as one expression (longest first, case aside), or null for none
function wordsPattern(words) {
    if (!words || !words.length) return null
    return new RegExp(words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
                           .sort((a, b) => b.length - a.length).join("|"), "gi")
}
// Where they are in a line: its characters' styles flagged (a hidden mark stays hidden)
function markWords(line, st, re) {
    if (!re) return
    let m
    for (re.lastIndex = 0; (m = re.exec(line));) {
        if (!m[0].length) { re.lastIndex++; continue }
        for (let i = m.index; i < m.index + m[0].length; i++) st[i] = Object.assign({}, st[i], { mark: true })
    }
}
// A line shown as the text it is (code, a table): only the search's words marked in it
function plain(line, re, c) {
    if (!re) return escape(line)
    const st = new Array(line.length)
    markWords(line, st, re)
    return spans(line, 0, line.length, st, c, 0, false)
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
// Each #123 outside code, links and hidden marks a link "tag:123", as a #tag with opts.tags (Tasks' note, #5003)
function numbers(line, from, st) {
    let m
    for (NUMBER.lastIndex = from; (m = NUMBER.exec(line));) {
        const a = m.index, d = a + m[1].length
        let free = a >= from
        for (let q = a; free && q < d; q++) free = !(st[q] && (st[q].code || st[q].link || st[q].hide || st[q].img))
        if (free) for (let q = a; q < d; q++) st[q] = Object.assign({}, st[q], { tag: m[1], tagLink: true })
    }
}
function same(x, y) {
    x = x || {}; y = y || {}
    return !!x.hide === !!y.hide && !!x.b === !!y.b && !!x.i === !!y.i && !!x.s === !!y.s && !!x.code === !!y.code
        && (x.link || "") === (y.link || "") && (x.tag || "") === (y.tag || "") && !!x.mark === !!y.mark
        && !!x.tagLink === !!y.tagLink && !x.img && !y.img
}
function piece(text, s, c, size, full) {
    if (s.hide) return `<span style="${full ? HIDE_FULL : HIDE}">${text}</span>`
    // Room for it, see-through: the picture is drawn over it (MarkdownImages), as Qt would decode a picture in the text
    // again each time it draws the text, a big one at every key
    if (s.img) text = `<img src="${BLANK}" width="${s.img[0]}" height="${s.img[1]}">`
    let style = ""
    if (s.b) style += `font-weight:${c.strong || 600}; `   // reading's bold (Markdown.strong, #4190)
    if (s.i) style += "font-style:italic; "
    if (s.s) style += "text-decoration:line-through; "
    if (s.code) style += `font-family:'${c.mono}'; color:${c.accent}; `
    if (s.tag) style += `color:${c.primary}; `
    // The search's word: reading's mark (Markdown.mark), the theme's primary faded
    if (s.mark) style += `background-color:${Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.4)}; color:${c.title}; `
    const span = style ? `<span style="${style}">${text}</span>` : text
    // A link is one too (an <a>, a character's place the same): ⌘ and a click opens it; a #tag the same with opts.tags
    const href = s.link || (s.tagLink && s.tag ? "tag:" + s.tag.slice(1) : "")
    if (href) return `<a href="${escape(href)}" style="color:${c.primary}; text-decoration:none">${span}</a>`
    return span
}

// What each line is, as Notes' reading view (Markdown.js) groups them into blocks: kind (blank, fence, code, table, rule,
// heading, quote, item, more: a line indented under an item, text) and the block it is in, so the editor leaves the
// same room between blocks as reading does and a note doesn't move as it goes from one to the other
function layout(lines, cursorLine) {
    const out = []
    let fence = false, block = -1, last = null
    for (let i = 0; i < lines.length; i++) {
        const line = lines[i]
        let kind
        if (fence || FENCE.test(line)) {
            kind = FENCE.test(line) ? "fence" : "code"
            if (kind === "fence") fence = !fence
        // A blank line with the cursor is the text about to be written there: a new line goes on in its paragraph,
        // and doesn't move as its first letter is typed
        } else if (!line.trim()) kind = i === cursorLine ? "text" : "blank"
        else if (Table.starts(lines, i)) {
            const n = Table.length(lines, i)
            for (let k = 0; k < n; k++) out.push({ kind: "table", block: block + 1, cat: "table", start: i, count: n })
            block++; last = "table"; i += n - 1
            continue
        }
        else if (RULE.test(line)) kind = "rule"
        else if (HEADING.test(line)) kind = "heading"
        else if (QUOTE.test(line)) kind = "quote"
        else if (ListEdit.item(line)) kind = "item"
        else if (/^[ \t]+\S/.test(line) && (last === "item" || last === "more")) kind = "more"
        else kind = "text"
        const cat = kind === "fence" || kind === "code" ? "code" : kind === "item" || kind === "more" ? "list" : kind
        if (kind !== "blank") {
            // A new block: another kind of line, a heading or rule (one line each), a fence opening, or a paragraph or
            // quote after a blank line (a list goes on over one)
            const prev = out.length ? out[out.length - 1] : null
            const lastCat = last === "fence" || last === "code" ? "code" : last === "item" || last === "more" ? "list" : last
            const fresh = cat !== lastCat || cat === "heading" || cat === "rule"
                       || (kind === "fence" && fence) || (prev && prev.kind === "blank" && cat !== "list")
            if (fresh) block++
            last = kind
        }
        out.push({ kind: kind, block: kind === "blank" ? -1 : block, cat: cat, box: kind === "item" && ListEdit.item(line).box !== null })
    }
    // A list of task boxes alone is a table in reading (Markdown.js' closeList): its own room, "tasks"
    const boxed = {}
    for (const k of out) if (k.kind === "item") boxed[k.block] = boxed[k.block] !== false && k.box
    for (const k of out) if (k.cat === "list" && boxed[k.block]) k.cat = "tasks"
    return out
}

// The room between blocks, in px, as Qt's rich text leaves it in reading (12 px around a paragraph, a list, code; 18 above
// a heading), on the last line before the gap, as the blank lines between take none. A quote and a list of task boxes
// are tables in reading, which take no room from the block above them (the box's cell its 2 px of padding), and
// rows a little taller than lines (TASK_ROW, the box's glyph): what reading leaves, measured, within a pixel or two.
const TASK_ROW = 5
const TASK_INDENT = -8     // its text where reading's box column leaves it
function gap(prev, next) {
    if (prev.cat === "tasks") return next.cat === "heading" ? 21 : next.cat === "quote" ? 6 : 18
    if (next.cat === "quote") return 0
    if (next.cat === "tasks") return 2
    return next.cat === "heading" ? 18 : 12
}

// The whole file: { html, runs, spans }. c is the look (AppLook): its colours, fonts and fontScale. opts.lineHeight: the
// lines' height in % (reading's: 135); opts.cursorLine: the line the cursor is on, whose blank line or code fence shows
// (elsewhere they take no room, as in reading)
function render(md, c, opts) {
    opts = opts || {}
    const lines = md.split("\n")
    // tables: each { from, to, line, count, md, drawn }: where it is, its lines, and whether it is drawn over its room
    const out = { runs: [], spans: [], atoms: [], tables: [] }
    const html = []
    const sizes = [0, 22, 19, 17, 15, 14, 14].map(n => Math.round(n * (c.fontScale || 1)))
    const lh = opts.lineHeight ? `line-height:${opts.lineHeight}%; ` : ""
    const P = "white-space:pre-wrap; margin-top:0px; "
    const para = (style, body) => body === "" ? `<p style="-qt-paragraph-type:empty; ${P}${style}"></p>`
                                               : `<p style="${P}${style}">${body}</p>`
    const kinds = opts.raw ? [] : layout(lines, opts.cursorLine)
    const words = wordsPattern(opts.words)
    // Each line's room below it: the gap after its block when it is the block's last line, else none
    const below = new Array(lines.length).fill(0)
    for (let i = 0, lastLine = -1; i <= lines.length; i++) {
        const k = kinds[i]
        if (k && k.kind === "blank") continue
        if (lastLine >= 0 && (!k || k.block !== kinds[lastLine].block)) below[lastLine] = k ? gap(kinds[lastLine], k) : 0
        else if (lastLine >= 0 && kinds[lastLine].cat === "tasks") below[lastLine] = TASK_ROW
        if (k) lastLine = i
    }
    let base = 0, levels = [], drawnTable = null
    for (let i = 0; i < lines.length; base += lines[i].length + 1, i++) {
        const line = lines[i]
        if (opts.raw) { html.push(para("margin-bottom:0px; " + lh, escape(line))); continue }
        const k = kinds[i]
        const mb = `margin-bottom:${below[i]}px; `
        const here = i === opts.cursorLine
        if (k.kind === "blank" || (k.kind === "fence" && !here)) {
            // No room but where the cursor is: a blank line is the room between blocks, which the margins give
            html.push(here ? para(mb + lh, escape(line)) : para(mb + "font-size:0.1pt; line-height:100%; ", escape(line)))
            continue
        }
        const mono = `font-family:'${c.mono}'; color:${c.accent}; `
        if (k.kind === "fence") { html.push(para(mb + mono + `color:${c.faint}; `, escape(line))); continue }
        if (k.kind === "code") { html.push(para(mb + mono, plain(line, words, c))); continue }
        if (k.kind === "table") {
            if (i === k.start) {
                const rows = lines.slice(i, i + k.count)
                const md = rows.join("\n")
                const cursorIn = opts.cursorLine >= i && opts.cursorLine < i + k.count
                const size = opts.table && !cursorIn ? opts.table.size(rows) : null
                out.tables.push({ from: base, to: base + md.length, line: i, count: k.count, md: md, drawn: !!size })
                drawnTable = size
                // Its room: the first character as big as the table, the rest of the line with no size
                if (size) {
                    html.push(para(mb, `<img src="${BLANK}" width="${size[0]}" height="${size[1]}">`
                                       + (line.length > 1 ? `<span style="${HIDE}">${escape(line.slice(1))}</span>` : "")))
                    continue
                }
            }
            if (drawnTable) { html.push(para(mb + "font-size:0.1pt; line-height:100%; ", `<span style="${HIDE}">${escape(line)}</span>`)); continue }
            html.push(para(mb + lh + `font-family:'${c.mono}'; `, plain(line, words, c)))
            continue
        }
        if (k.kind === "rule") { levels = []; html.push(para(mb + lh + `color:${c.faint}; `, escape(line))); continue }
        // A line that is only an HTML comment (Story's draft markers, #4118) reads as a note beside the text, faint and
        // small, shown as it is. With opts.hideComments it is unseen but on the cursor's line, so the cursor never types
        // into a line unseen: an app marks it otherwise (Story's draft card, #4208). An opening one keeps its line's
        // room and COMMENT_ROOM more (the card's head, its buttons); a closing one (<!-- /…) only COMMENT_ROOM.
        if (COMMENT.test(line)) {
            const small = `font-size:${Math.round(12 * (c.fontScale || 1))}px; `
            if (opts.hideComments && !here && /^\s*<!--\s*\//.test(line))
                html.push(para(`margin-bottom:${below[i] + COMMENT_ROOM}px; font-size:0.1pt; line-height:100%; `, escape(line)))
            else if (opts.hideComments && !here)
                html.push(para(`margin-bottom:${below[i] + COMMENT_ROOM}px; ` + lh + "color:transparent; " + small, escape(line)))
            else html.push(para(mb + lh + `color:${c.faint}; ` + small, escape(line)))
            continue
        }

        const st = new Array(line.length)
        let m, from = 0, style = mb + lh, wrap = null
        const it = ListEdit.item(line)
        if (k.kind === "heading") {
            m = line.match(HEADING)
            levels = []
            from = m[1].length
            const n = m[1].trim().length
            style += `font-size:${sizes[n]}px; font-weight:600; color:${c.title}; `
        } else if (k.kind === "quote") {
            m = line.match(QUOTE)
            from = m[0].length
            const depth = (m[0].match(/>/g) || []).length
            style += `margin-left:${17 * depth}px; color:${c.dim}; `
        } else if (k.kind === "item") {
            // Its level among the items above it: deeper than the last one's indent nests under it
            const col = columns(it.indent)
            while (levels.length && levels[levels.length - 1] > col) levels.pop()
            if (!levels.length || levels[levels.length - 1] < col) levels.push(col)
            from = it.content
            const ordered = /\d/.test(it.marker)
            const done = it.box !== null && it.box !== " "     // ticked, as reading shows it: the box alone
            const li = it.box !== null ? ` class="${done ? "checked" : "unchecked"}"` : ""
            const tag = ordered ? "ol" : "ul"
            const start = ordered ? ` start="${parseInt(it.marker)}"` : ""
            wrap = [`<${tag}${start} style="margin-top:0px; margin-bottom:0px; -qt-list-indent:${levels.length}">`
                    + `<li${li} style="${P}${style}${k.cat === "tasks" ? `margin-left:${TASK_INDENT}px; ` : ""}">`, `</li></${tag}>`]
        } else if (k.kind === "more") {
            // A line indented under an item goes on with its text, at the item's text's place
            from = line.match(/^[ \t]+/)[0].length
            style += `margin-left:${40 * Math.max(1, levels.length)}px; `
        } else levels = []

        if (from) {
            for (let q = 0; q < from; q++) st[q] = { hide: true }
            out.runs.push({ from: base, to: base + from, kind: "prefix" })
        }
        const atoms = out.atoms.length
        inline(line, base, from, st, out, opts.pending, opts.image)
        // A line with a picture in it: the lines' height (a %) would stretch the picture's line with it
        if (out.atoms.length > atoms && lh) { style = style.replace(lh, ""); if (wrap) wrap[0] = wrap[0].replace(lh, "") }
        if (opts.tags) for (let q = 0; q < st.length; q++) if (st[q] && st[q].tag && !st[q].link) st[q] = Object.assign({}, st[q], { tagLink: true })
        if (opts.numbers) numbers(line, from, st)
        markWords(line, st, words)
        const full = line.slice(from).trim() === ""
        const body = spans(line, 0, line.length, st, c, 0, full)
        html.push(wrap ? wrap[0] + body + wrap[1] : para(style, body))
    }
    out.html = "<html><body>" + html.join("") + "</body></html>"
    out.runs.sort((x, y) => x.from - y.from)
    return out
}
