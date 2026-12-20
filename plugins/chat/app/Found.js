.pragma library
// A conversation's messages searched (#5534): what the hits show and where one is among the lines drawn. Pure, tested
// in node (found_test.py). The search itself is soju's (backend/search.py); local() is the demo's, over its own lines.

// The words of the search, each a part to mark: soju matches words, so each is looked for apart
function words(q) {
    return q.trim().toLowerCase().split(/\s+/).filter(w => w.length > 0)
}

function escape(t) {
    return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
}

// A hit's text as StyledText, the words searched for in bold and colour (a #rrggbb); everything else as written, never
// as links or formatting (a message's own < and & stay text)
function marked(text, q, color) {
    const ws = words(q)
    const low = text.toLowerCase()
    const spans = []
    for (const w of ws) {
        let i = low.indexOf(w)
        while (i >= 0) { spans.push([i, i + w.length]); i = low.indexOf(w, i + w.length) }
    }
    spans.sort((a, b) => a[0] - b[0])
    let out = "", at = 0
    for (const s of spans) {
        if (s[0] < at) { if (s[1] > at) { out += mark(text.slice(at, s[1]), color); at = s[1] } continue }
        out += escape(text.slice(at, s[0])) + mark(text.slice(s[0], s[1]), color)
        at = s[1]
    }
    return out + escape(text.slice(at))
}
function mark(t, color) { return "<b><font color=\"" + color + "\">" + escape(t) + "</font></b>" }

// The demo's search over the lines it has: every word in a message's text, newest first
function local(lines, q) {
    const ws = words(q)
    if (!ws.length) return []
    return lines.filter(m => (m.kind === "msg" || m.kind === "action") && ws.every(w => m.text.toLowerCase().indexOf(w) >= 0))
                .slice().reverse()
}

// The row drawn (Lines.js) that has the hit: its own run's row, or the burst it joined (a row's time is its first
// line's, so the last message row at or before the hit's time). -1 when none is
function rowOf(rows, hit) {
    const own = "msg|" + hit.time + "|" + (hit.from || "") + "|"
    const exact = rows.findIndex(r => r.type === "msg" && r.key.indexOf(own) >= 0)
    if (exact >= 0) return exact
    let n = -1
    for (let i = 0; i < rows.length; i++) if (rows[i].type === "msg" && rows[i].time <= hit.time) n = i
    return n
}

// Two lists of lines, each oldest first, as one (a found message's page put among the lines the window has, which may
// hold an older page that came meanwhile); a line with the same id once
function merge(a, b) {
    const ids = {}
    for (const m of b) if (m.id) ids[m.id] = true
    const add = a.filter(m => !m.id || !ids[m.id])
    const out = []
    let i = 0, j = 0
    while (i < add.length || j < b.length) {
        if (j >= b.length || i < add.length && add[i].time <= b[j].time) out.push(add[i++])
        else out.push(b[j++])
    }
    return out
}
