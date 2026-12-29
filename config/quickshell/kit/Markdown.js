.pragma library
.import "MarkdownTable.js" as Table
.import "MarkdownSyntax.js" as Syntax
.import "MarkdownDomains.js" as Domains
.import "WebAddress.js" as WebAddress
.import "CodeBlock.js" as CodeBlock

// A note's Markdown as the HTML Qt's rich text shows (Notes' NoteView.qml, Inbox's MessageView.qml). Qt's own MarkdownText would do, but it colours links
// its own blue whatever the theme, and it passes HTML in the note through, pictures from the web and all. This one knows
// what notes use (headings, paragraphs, lists and checkboxes, quotes, code, rules, tables, bold, italic, code, links) and shows
// anything else, HTML included, as the text it is: a note Claude wrote can't load anything or look like something else.
// Optional parts of the look, for a view other than a note's (Ask Claude's answers, AskClaudeMarkdown.js): c.headings,
// the headings' sizes in px by level (index 1-6); c.code, a background behind code blocks; c.tags false: no #tag links.

// Code's font: c.mono (AppLook's, Theme.mono: JetBrains Mono). Without a family Qt's rich text takes fontconfig's
// monospace, which is Noto Sans Mono on Fedora, wider and taller beside Inter (#4040). No size of its own: JetBrains
// Mono's x-height is Inter's (0.55 em), so it reads the same size at the text's px; Qt's rich text has no em sizes anyway.
function mono(c) { return c.mono ? `font-family:'${c.mono}'; ` : "" }

// **bold**'s weight: the look's strong (AppLook, the theme's DemiBold), 600 for a look without one (#4190)
function strong(c) { return c.strong || 600 }

// The schemes a link may open: the web, mail, and an app's own ref: (ClaudeReply.refs). Not file:, smb: and the like,
// whose address a link's text would hide; MarkdownEditor's ⌘-click asks the same (#4775).
function safeUrl(url) { return /^(https?:\/\/|mailto:|ref:)/i.test(url) }

function escape(s) { return Syntax.escape(s) }

// Bold, italic, strike, code and links inside a line; c is the look (AppLook): its colours go in as styles
function inline(text, c) {
    const codes = []
    // Code first, so nothing inside it is read as Markdown
    let s = text.replace(/`([^`]+)`/g, (m, code) => { codes.push(code); return "\u0000" + (codes.length - 1) + "\u0000" })
    s = escape(s)
    // A made link's address (and a bare address's whole link) waits as a placeholder too, so the emphasis below
    // doesn't put <i> into an href: https://example.com/_foo_ (#4775). A label keeps its emphasis; an address in it is
    // text, held as it is: a link inside the link would open instead of it. Where a bare one ends: WebAddress.js.
    const links = []
    const hold = html => { links.push(html); return "\u0001" + (links.length - 1) + "\u0001" }
    const bare = (words, made) => WebAddress.split(words, true).map((part, i) => i % 2 ? hold(made(part)) : part).join("")
    const link = url => `<a href="${url}" style="color:${c.primary}; text-decoration:none">${url}</a>`
    s = s.replace(/!?\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;[^)]*&quot;)?\)/g, (m, label, url) => {
        if (!safeUrl(url)) return label     // a link to a file or elsewhere: its text alone (ref: ClaudeReply.refs)
        return `<a href="${hold(url)}" style="color:${c.primary}; text-decoration:none">${bare(label, url => url) || hold(url)}</a>`
    })
    s = bare(s.replace(WebAddress.ANGLED_ESCAPED, (m, url) => hold(link(url))), link)
    // The tail is lazy (??): a greedy one made "**A** x **B**" one span, "A** x **B", as a lone letter tries it first (#5600)
    s = s.replace(/\*\*(\S(?:.*?\S)??)\*\*|__(\S(?:.*?\S)??)__/g, (m, a, b) => `<span style="font-weight:${strong(c)}">${a || b}</span>`)
    s = s.replace(/(^|[^\w*])\*(\S(?:.*?\S)??)\*(?!\w)|(^|[^\w_])_(\S(?:.*?\S)??)_(?!\w)/g,
                  (m, p1, a, p2, b) => `${p1 || p2 || ""}<i>${a || b}</i>`)
    s = s.replace(/~~(\S(?:.*?\S)??)~~/g, "<s>$1</s>")
    s = tags(s, c).replace(/\u0001(\d+)\u0001/g, (m, i) => links[+i])
    return s.replace(/\u0000(\d+)\u0000/g, (m, i) => `<code style="${mono(c)}color:${c.accent}">${escape(codes[+i])}</code>`)
}

// A note's #tags as links ("tag:NAME": a click shows the tag's notes, NoteView.qml), by lib/tags.py's pattern: keep the
// two alike. Not inside a link already made (its text or address), nor in code, which is still a placeholder here.
// Its letters: Syntax.L.
const L = Syntax.L
const TAG = new RegExp(`(^|[\\s(\\[])#([${L}][${L}0-9_/-]*[${L}0-9_]|[${L}])`, "g")
function tags(s, c) {
    if (c.tags === false) return s
    return s.split(/(<a [^>]*>.*?<\/a>)/).map((part, i) => i % 2 ? part : part.replace(TAG, (m, before, tag) =>
        `${before}<a href="tag:${tag}" style="color:${c.primary}; text-decoration:none">#${tag}</a>`)).join("")
}

// An app's own names in Markdown as links of the ref: scheme (ClaudeReply.refs: Story's drafts #4118, Tasks' #N
// #4148): refs a RegExp with the g flag, its first group the id the link carries, its whole match the link's text. Not
// inside `code`, a link already written or a web address, where a link would only break the one there.
const REF_SKIP = /(`[^`\n]*`|!?\[[^\]\n]*\]\([^)\n]*\)|https?:\/\/[^\s<]+)/
function refLinks(md, refs) {
    if (!refs) return md
    return md.split(REF_SKIP).map((piece, i) => i % 2 ? piece
        : piece.replace(refs, (all, id) => "[" + all + "](ref:" + encodeURIComponent(id) + ")")).join("")
}

// Bare web addresses ("phoronix.com") in html()'s output as https:// links: Claude's replies, not notes (MarkdownDomains.js, #5398)
function domainLinks(rich, c) { return Domains.links(rich, c) }

// html() with no link but an app's own (ref:): any other's address is shown after its text, as text (#5133). For a Claude
// that reads what strangers write: an address it was talked into writing could carry what it has read away at a click,
// and a label hides where it goes.
// Tag by tag, as a bare address in a link's text is a link inside that link.
function refsOnly(rich) {
    const out = [], open = []           // the links around: { kept, url, at: where its text starts in out }
    for (const part of rich.split(/(<a [^>]*>|<\/a>)/)) {
        if (part === "</a>") {
            const a = open.pop()
            if (!a) continue
            if (a.kept) out.push(part)
            else if (!/^(tag|box):/.test(a.url) && out.slice(a.at).join("") !== a.url) out.push(" (" + a.url + ")")
        } else if (part.startsWith("<a ")) {
            const url = (/href="([^"]*)"/.exec(part) || ["", ""])[1]
            const kept = /^ref:/.test(url) && !open.some(a => a.kept)
            if (kept) out.push(part)
            open.push({ kept: kept, url: url, at: out.length })
        } else out.push(part)
    }
    for (const a of open) if (a.kept) out.push("</a>")
    return out.join("")
}

// A command written inline (`sudo rpm -e …`) as a fenced block of its own, so ClaudeReply gives it a copy button
// (#4153): Claude's question card names the command the user should run, and selecting it out of a sentence was the
// only way to copy it. A span counts as a command when it has a space and is at least LIFT_MIN long; a short `-e` or
// `tasks show` stays in its sentence. Not inside a fence, nor in a table row, whose cell a fence would break.
const LIFT_MIN = 20
function isCommand(code) { return /\s/.test(code.trim()) && code.trim().length >= LIFT_MIN }
function liftCommands(md) {
    let fenced = false
    return md.replace(/\r\n?/g, "\n").split("\n").map(line => {
        if (Syntax.FENCE.test(line)) { fenced = !fenced; return line }
        if (fenced || /^\s*\|/.test(line)) return line
        // the sentence's mark right after a lifted command goes with it: a "." or "?" alone under the block read as a
        // stray (#4179, as Companion's markdown.js has it)
        return line.replace(/`([^`\n]+)`([.,;:!?]*)/g, (all, code) => isCommand(code)
            ? "\n```\n" + code.trim() + "\n```\n" : all)
    }).join("\n")
}

// The same for a reply (ClaudeReply, #6031), whose sentences stay whole: only a command alone on its line, with at most a
// sentence's mark after it. Companion's markdown.js has it too (commandLine).
function liftLines(md) {
    let fenced = false
    return md.replace(/\r\n?/g, "\n").split("\n").map(line => {
        if (Syntax.FENCE.test(line)) { fenced = !fenced; return line }
        const code = fenced ? null : /^\s*`([^`]+)`[.,;:!?]*\s*$/.exec(line)
        return code && isCommand(code[1]) ? "```\n" + code[1].trim() + "\n```" : line
    }).join("\n")
}

function columns(indent) { return Syntax.columns(indent) }

// A list item's opening, in the lists open (html()'s): at the column of a list's own items it is the next of them, past
// it it starts a list inside the item above, before it it closes lists until it is at one's level. The nesting is a
// little looser than CommonMark's (an item's text column): two spaces nest under "1." too, as many notes are written,
// and a kind that changes at a level starts a new list there, as CommonMark has it.
function openItem(lists, out, at, marker, space) {
    while (lists.length && at < lists[lists.length - 1].at) closeList(lists, out)
    const kind = /\d/.test(marker) ? "ol" : "ul"
    const top = lists[lists.length - 1]
    if (top && at < Math.min(top.at + 2, top.text)) {
        if (top.kind === kind) { top.ends.push(out.length); out.push("</li>"); return }
        closeList(lists, out)                  // its new list goes where this one was
    }
    // An ordered list starts at its first number ("3." goes on from a list broken by a paragraph)
    const n = parseInt(marker)
    out.push(kind === "ol" && n !== 1 ? `<ol start="${n}">` : `<${kind}>`)
    lists.push({ kind, at, text: at + marker.length + space, open: out.length - 1, boxes: true, items: [], ends: [] })
}

// A list of checkboxes alone has no bullets before them (Jari, #3881): the box is the item's mark. Qt's rich text has
// no bulletless list (list-style-type: none is drawn as a disc), so such a list becomes a table whose first column is
// the indent. Known only once the list ends, so its tags are changed then; a list with any other item keeps bullets
function closeList(lists, out) {
    const l = lists.pop()
    if (!(l.kind === "ul" && l.boxes)) { out.push(`</li></${l.kind}>`); return }
    out[l.open] = `<table cellspacing="0" cellpadding="2">`
    for (const i of l.items) out[i] = out[i].replace(/^<li>/, `<tr><td width="18"></td><td>`)
    for (const i of l.ends) out[i] = "</td></tr>"
    out.push("</td></tr></table>")
}

// The whole note; c is the look, for the colours
function html(md, c) {
    const lines = md.replace(/\r\n?/g, "\n").split("\n")
    const out = []
    let para = [], fence = null, opening = "", quote = [], boxes = 0
    // The lists open, outermost first: each one's kind (ol, ul) and its marker's column. An item stays open (no </li>)
    // until the next one at its level, so a list nested in it is inside it and Qt numbers the outer one on after it
    // (with each item closed, every "1." under a nested list started again at 1).
    let lists = [], gap = false
    // Drawn for Inter; c.fontScale (AppLook's, from Theme) sizes them for another font as the rest of the window
    const sizes = c.headings || [0, 22, 19, 17, 15, 14, 14].map(n => Math.round(n * (c.fontScale || 1)))
    // On c.code, a block sits in a table's cell: Qt's rich text has no padding for a <pre> of its own
    const pre = c.code ? `<table width="100%" cellpadding="10" cellspacing="0" bgcolor="${c.code}"><tr><td><pre style="${mono(c)}color:${c.accent}">`
                       : `<pre style="${mono(c)}color:${c.accent}">`
    const endPre = c.code ? "</pre></td></tr></table>" : "</pre>"
    function flushPara() { if (para.length) out.push(`<p>${para.map(l => inline(l, c)).join("<br>")}</p>`); para = [] }
    function flushList() { while (lists.length) closeList(lists, out); gap = false }
    function flushQuote() {
        if (!quote.length) return
        out.push(`<table width="100%" cellpadding="0" cellspacing="0"><tr><td width="3" bgcolor="${c.line}"></td>`
                 + `<td style="padding-left:14px; color:${c.dim}">${quote.map(l => inline(l, c)).join("<br>")}</td></tr></table>`)
        quote = []
    }
    function flush() { flushPara(); flushList(); flushQuote() }

    for (let i = 0; i < lines.length; i++) {
        const line = lines[i]
        if (fence !== null) {
            if (Syntax.FENCE.test(line)) {
                out.push(`${pre}${escape(CodeBlock.text(opening, fence))}${endPre}`)
                fence = null
            } else fence.push(line)
            continue
        }
        let m
        if (Syntax.FENCE.test(line)) { flush(); fence = []; opening = line; continue }
        // A blank line between items keeps the list going ("1. a", "", "2. b" is one list): it ends at what isn't in it
        if (!line.trim()) { flushPara(); flushQuote(); gap = lists.length > 0; continue }
        if ((m = line.match(/^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/))) {
            flush()
            const n = m[1].length
            // Room above a heading, more than below it, so it reads as the start of what follows; none at the very top
            const above = out.length ? "margin-top:18px; " : ""
            out.push(`<p style="${above}font-size:${sizes[n]}px; font-weight:600; color:${c.title}">${inline(m[2], c)}</p>`)
            continue
        }
        // Before the rule: a table's separator ("|---|") would read as one
        if (Table.starts(lines, i)) {
            flush()
            const n = Table.length(lines, i)
            out.push(Table.html(lines.slice(i, i + n), inline, c))
            i += n - 1
            continue
        }
        if (/^\s{0,3}([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); out.push("<hr>"); continue }
        if ((m = line.match(/^\s*>\s?(.*)$/))) { flushPara(); flushList(); quote.push(m[1]); continue }
        if ((m = line.match(/^(\s*)([-*+]|\d+[.)])(\s+)(.*)$/))) {
            flushPara(); flushQuote()
            openItem(lists, out, columns(m[1]), m[2], m[3].length)
            gap = false
            let item = m[4]
            const box = item.match(/^\[([ xX])\]\s+(.*)$/)
            // A box is a link to itself ("box:K", the K-th as ListEdit.boxes counts them): a click ticks it (TaskBoxes.qml)
            const mark = box ? `<a href="box:${boxes++}" style="color:${c.primary}; text-decoration:none">${box[1] === " " ? "☐" : "☑"}</a> ` : ""
            if (box) item = box[2]
            else lists[lists.length - 1].boxes = false
            lists[lists.length - 1].items.push(out.length)
            out.push(`<li>${mark}${inline(item, c)}`)
            continue
        }
        // An indented line under an item goes on with it, after a blank line too (Qt's rich text has no bulletless
        // item). The last line out is that item's own, its </li> still to come.
        if (lists.length && (m = line.match(/^(\s+)\S/)) && columns(m[1]) >= 2) {
            out[out.length - 1] += `${gap ? "<br>" : ""}<br>${inline(line.trim(), c)}`
            gap = false
            continue
        }
        flushList(); flushQuote()
        para.push(line.trim())
    }
    if (fence !== null) out.push(`${pre}${escape(CodeBlock.text(opening, fence))}${endPre}`)
    flush()
    return out.join("\n")
}

// The search's words marked in the note's HTML (html()'s): in its text only, never inside a tag or an entity, each
// match case aside, as notes.py finds them. words are lower case. The mark is the theme's primary, faded: its selection
// colour is too near the background to find a word by.
function mark(html, words, c) {
    if (!words.length) return html
    const pattern = new RegExp(words.map(w => escape(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
                                    .sort((a, b) => b.length - a.length).join("|"), "gi")
    const p = c.primary
    const style = `background-color:${Qt.rgba(p.r, p.g, p.b, 0.4)}; color:${c.title}`
    // Tags and entities kept as they are; the text between them marked
    return html.split(/(<[^>]*>|&[#\w]+;)/).map((part, i) =>
        i % 2 ? part : part.replace(pattern, m => `<span style="${style}">${m}</span>`)).join("")
}
