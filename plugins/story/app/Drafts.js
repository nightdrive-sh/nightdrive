.pragma library

// Claude's drafts in the text being written (#4118), as lib/drafts.py writes them: plain Markdown between two comments,
//   <!-- draft d3: Jack and Darlene meet -->
//   …its lines…
//   <!-- /draft d3 -->
// and a draft accepted in its middle comes in parts with the same id. Here the window finds them in its editor's text
// and works out what accepting or rejecting one, or a line of one, changes: a list of changes as the kit's
// MarkdownEditor.edit() takes them ([at, text] an insert, [at, -n] n characters removed, each in the text the ones
// before left), so ⌘Z undoes it as one step. Pure functions over the text: nothing here knows the editor.
//
// A draft's lines are its non-blank ones; the blank ones between them go with the text around them. Accepting a line
// makes it plain text where it is: the markers close the draft before it and open it again after it. Rejecting one
// takes it out, with the blank line it would leave. A draft with no lines left goes, markers and all.

const OPEN = /^<!-- draft (d\d+)(?::[ \t]*(.*?))?[ \t]*-->[ \t]*$/
const CLOSE = /^<!-- \/draft (d\d+) -->[ \t]*$/

// The text's lines, each { start, end (its newline's place, or the text's end), text }
function lines(text) {
    const out = []
    let at = 0
    for (const t of text.split("\n")) {
        out.push({ start: at, end: at + t.length, text: t })
        at += t.length + 1
    }
    return out
}

// The drafts' parts in order: { id, title, open, close (line indexes), lines (the non-blank lines' indexes), from, to
// (the part's place in the text, its markers' lines included) }. An opening marker without its closing one is text.
function parts(text) {
    const ls = lines(text), out = []
    for (let i = 0; i < ls.length; i++) {
        const m = OPEN.exec(ls[i].text)
        if (!m) continue
        let end = -1
        for (let j = i + 1; j < ls.length; j++)
            if (CLOSE.test(ls[j].text) || OPEN.test(ls[j].text)) { end = j; break }
        const c = end >= 0 ? CLOSE.exec(ls[end].text) : null
        if (!c || c[1] !== m[1]) continue
        const body = []
        for (let j = i + 1; j < end; j++) if (ls[j].text.trim()) body.push(j)
        out.push({ id: m[1], title: m[2] || "", open: i, close: end, lines: body, from: ls[i].start, to: ls[end].end })
        i = end
    }
    return out
}

// The draft ids in the text, each once
function ids(text) {
    const seen = []
    for (const p of parts(text)) if (seen.indexOf(p.id) < 0) seen.push(p.id)
    return seen
}

// Where pos is: { part, line (the draft line's index, -1 on a marker or a blank line) }, or null outside every draft
function at(text, pos) {
    const ls = lines(text)
    for (const p of parts(text)) {
        if (pos < p.from || pos > p.to) continue
        let line = -1
        for (const j of p.lines) if (pos >= ls[j].start && pos <= ls[j].end) line = j
        return { part: p, line: line }
    }
    return null
}

// Line i taken out whole, its newline with it (the last line: the newline before it)
function removeLines(ls, from, to) {
    const last = to === ls.length - 1
    const start = last && from > 0 ? ls[from].start - 1 : ls[from].start
    const end = last ? ls[to].end : ls[to + 1].start
    return [start, -(end - start)]
}

// Accepting or rejecting a line: { changes, cursor } with cursor the place to go on from in the text the changes
// leave: the draft's next line, so the same key takes the lines one by one, else the end of the line accepted
function line(text, part, i, accept) {
    const ls = lines(text)
    const k = part.lines.indexOf(i)
    if (k < 0) return null
    const prev = k > 0 ? part.lines[k - 1] : -1
    const next = k < part.lines.length - 1 ? part.lines[k + 1] : -1
    const open = ls[part.open].text + "\n", close = "<!-- /draft " + part.id + " -->\n"
    let changes
    if (prev < 0 && next < 0)
        changes = accept ? [removeLines(ls, part.close, part.close), removeLines(ls, part.open, part.open)]
                         : whole(text, part)
    else if (accept) {
        // Later places first, so each change's place is still the one worked out here
        changes = []
        if (next >= 0) changes.push([ls[next].start, open])
        if (prev < 0) changes.push(removeLines(ls, part.open, part.open))
        if (next < 0) changes.unshift(removeLines(ls, part.close, part.close))
        if (prev >= 0) changes.push([ls[prev + 1].start, close])
    } else {
        // The line goes with the blank lines after it, so no gap is left; the first and the last with those between
        // it and the marker too
        changes = [prev < 0 ? removeLines(ls, part.open + 1, next - 1)
                 : next < 0 ? removeLines(ls, prev + 1, part.close - 1)
                 : removeLines(ls, i, next - 1)]
    }
    const goTo = next >= 0 ? ls[next].start : accept ? ls[i].end : (prev >= 0 ? ls[prev].end : part.from)
    return { changes: changes, cursor: moved(changes, goTo) }
}

// A part rejected: its lines and markers, and one of the blank lines around it, so no gap of two is left
function whole(text, part) {
    const ls = lines(text)
    let to = part.close
    if (to + 1 < ls.length && !ls[to + 1].text.trim() && (part.open === 0 || !ls[part.open - 1].text.trim())) to++
    return [removeLines(ls, part.open, to)]
}

// The whole draft id, every part of it: accepted (its markers gone) or rejected (gone). Later parts first.
function draft(text, id, accept) {
    const ls = lines(text), changes = []
    const ps = parts(text).filter(p => p.id === id)
    if (!ps.length) return null
    for (let n = ps.length - 1; n >= 0; n--) {
        const p = ps[n]
        if (accept) changes.push(removeLines(ls, p.close, p.close), removeLines(ls, p.open, p.open))
        else changes.push(whole(text, p)[0])
    }
    // Accepted: the cursor at the end of its text; rejected: where it was
    const last = ps[ps.length - 1]
    const goTo = accept ? (last.close > last.open + 1 ? ls[last.close - 1].end : ls[last.open].start) : ps[0].from
    return { changes: changes, cursor: moved(changes, goTo) }
}

// A place in the text after the changes: an insert at it or before it moves it on, a removal before it moves it back
function moved(changes, p) {
    for (const c of changes) {
        if (typeof c[1] === "string") { if (c[0] <= p) p += c[1].length }
        else if (c[0] < p) p -= Math.min(-c[1], p - c[0])
    }
    return p
}
