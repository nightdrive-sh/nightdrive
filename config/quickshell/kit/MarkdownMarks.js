.pragma library
.import "ListEdit.js" as ListEdit
.import "Words.js" as Words
.import "MarkdownSyntax.js" as Syntax

// The rules for the cursor and deleting around the Markdown editor's hidden marks (MarkdownDoc.qml, #4092): plain
// functions over the Markdown and where LiveMarkdown.js hid its marks, so they can be tested without an editor.
//
// Marks next to each other ("**_" closing bold and opening italic, or a line's "- " and a "**" after it) are one zone:
// to the eye a zone is one place, so the cursor stops at one end of it (settle), and never before a line's mark
// ("# ", "- [ ] "), where it would write in front of it.
//
// A picture (![](path), #4141) is an atom: drawn as one character, so the cursor is only ever before or after it, ← →
// step over it whole, ⌫ after it and ⌦ before it take it whole, and a selection with a part of it takes all of it.

// The marks as one render left them: zones (runs next to each other, each { from, to, kinds, runs }), the pairs and
// the atoms ({ from, to }, in order)
function make(runs, spans, atoms) {
    const zones = []
    for (const r of runs) {
        const z = zones[zones.length - 1]
        if (z && z.to === r.from) { z.to = r.to; z.kinds.push(r.kind); z.runs.push(r) }
        else zones.push({ from: r.from, to: r.to, kinds: [r.kind], runs: [r] })
    }
    return { zones: zones, spans: spans, atoms: atoms || [] }
}

// The atom p is inside (not at its ends), the one starting at p, the one ending at p: or null
function atomIn(m, p) { return m.atoms.find(a => a.from < p && p < a.to) || null }
function atomAt(m, p) { return m.atoms.find(a => a.from === p) || null }
function atomBefore(m, p) { return m.atoms.find(a => a.to === p) || null }

// The zone holding the character at i, or null
function zoneAt(m, i) {
    let lo = 0, hi = m.zones.length - 1
    while (lo <= hi) {
        const mid = (lo + hi) >> 1, z = m.zones[mid]
        if (i < z.from) hi = mid - 1
        else if (i >= z.to) lo = mid + 1
        else return z
    }
    return null
}
// The zone the place p is at the end of
function zoneBefore(m, p) { const z = p > 0 ? zoneAt(m, p - 1) : null; return z && z.to === p ? z : null }
function isPrefix(z) { return z && z.kinds[0] === "prefix" }

// lastIndexOf with -1 looks at index 0 all the same: a text starting with "\n" gave the next line (#4775)
function lineStart(text, p) { return p > 0 ? text.lastIndexOf("\n", p - 1) + 1 : 0 }
function lineEnd(text, p) { const e = text.indexOf("\n", p); return e < 0 ? text.length : e }
// Where the line's text starts to the eye: past its mark and any marks right after it
function visualStart(m, text, p) {
    const ls = lineStart(text, p), z = zoneAt(m, ls)
    return z && z.from === ls ? z.to : ls
}

// One character on or back, a letter with its accents, an emoji with its parts (surrogates, joiners, modifiers) as one
function joins(s, i) {
    const c = s.charCodeAt(i)
    if ((c >= 0x300 && c <= 0x36f) || (c >= 0x1ab0 && c <= 0x1aff) || (c >= 0x20d0 && c <= 0x20ff)) return true
    if (c === 0xfe0e || c === 0xfe0f || c === 0x200d) return true
    return c === 0xd83c && s.charCodeAt(i + 1) >= 0xdffb && s.charCodeAt(i + 1) <= 0xdfff     // a skin tone
}
function unit(s, i) { const c = s.charCodeAt(i); return c >= 0xd800 && c <= 0xdbff && i + 1 < s.length ? 2 : 1 }
function next(s, i) {
    if (i >= s.length) return s.length
    i += unit(s, i)
    while (i < s.length && joins(s, i)) {
        const zwj = s.charCodeAt(i) === 0x200d
        i += unit(s, i)
        if (zwj && i < s.length) i += unit(s, i)
    }
    return i
}
function prev(s, i) {
    // From the line's start or the text's, a whole cluster back: walk on from a safe point before it
    const ls = s.lastIndexOf("\n", i - 1) + 1
    let p = Math.max(ls, i - 32), last = p
    while (p < i) { last = p; p = next(s, p) }
    return i > 0 && i === ls ? i - 1 : last
}

// The place the cursor may be at, for p: a zone's start, so that what is typed there takes the look of the letter
// before it, as in a word processor ("bold|**" goes on bold, "x |**bold**" plain); but past a line's own marks and
// whatever marks open its text ("# |", "- **|bold**"), where it would write in front of them. The empty pair ⌘B left
// (pending) keeps the cursor between its marks.
function settle(m, text, p, pending) {
    if (pending && p === pending.at) return p
    const at = atomIn(m, p)
    if (at) return at.to
    const z = zoneAt(m, p) || zoneBefore(m, p)
    if (!z) return p
    if (isPrefix(z) || z.from === lineStart(text, z.from)) return z.to
    return z.from
}

// → and ←: over a zone as over nothing, then one character
function right(m, text, p) {
    if (p >= text.length) return p
    const z = zoneAt(m, p)
    const q = z ? z.to : p
    if (q >= text.length) return q
    const at = atomAt(m, q)
    return settle(m, text, at ? at.to : next(text, q))
}
function left(m, text, p) {
    if (p <= 0) return settle(m, text, 0)
    const z = zoneBefore(m, p) || zoneAt(m, p - 1)
    const q = z ? z.from : p
    if (q <= 0) return settle(m, text, 0)
    const at = atomBefore(m, q)
    return settle(m, text, at ? at.from : prev(text, q))
}

// The changes that take from..to, the marks there kept: a pair partly in it keeps its marks (bold on what is left of
// it), one wholly in it goes, and so does one whose text is all taken (no "****" left behind). The line's own mark
// stays when from is in it ("# " of a heading whose text is taken); the marks of the lines after from's go with them,
// as those lines join it. Changes last place first, each [at, -n].
function cut(m, text, from, to) {
    for (const a of m.atoms) {                  // a picture goes whole or not at all
        if (a.from < from && from < a.to) from = a.from
        if (a.from < to && to < a.to) to = a.to
    }
    let lo = from, hi = to
    const keep = {}, extra = []
    const ls = lineStart(text, from), z0 = zoneAt(m, ls)
    if (isPrefix(z0) && z0.from === ls) for (let k = from; k < Math.min(z0.runs[0].to, to); k++) keep[k] = true
    for (const s of m.spans) {
        if (s.d <= from || s.a >= to) continue
        if (s.a >= from && s.d <= to) continue
        if (s.b < s.c && s.b >= from && s.c <= to) {
            extra.push([s.a, s.b], [s.c, s.d])
            lo = Math.min(lo, s.a); hi = Math.max(hi, s.d)
            continue
        }
        for (let k = Math.max(s.a, from); k < Math.min(s.b, to); k++) keep[k] = true
        for (let k = Math.max(s.c, from); k < Math.min(s.d, to); k++) keep[k] = true
    }
    const gone = k => (k >= from && k < to && !keep[k]) || extra.some(e => k >= e[0] && k < e[1])
    const out = []
    for (let k = lo; k < hi;) {
        if (!gone(k)) { k++; continue }
        let e = k
        while (e < hi && gone(e)) e++
        out.push([k, -(e - k)])
        k = e
    }
    return out.reverse()
}

// ⌫ with nothing selected: { changes, cursor }, or null for nothing to do
function backspace(m, text, p) {
    const ls = lineStart(text, p), z0 = zoneAt(m, ls)
    if (p <= visualStart(m, text, p)) {
        // At a line's start: its heading or list mark first, as a word processor's ⌫ takes the style; then the
        // line joins the one above
        if (isPrefix(z0) && z0.from === ls) {
            const n = z0.runs[0].to - ls
            return { changes: [[ls, -n]], cursor: Math.max(ls, p - n) }     // the cursor before the mark: at the line's start
        }
        if (ls === 0) return null
        return { changes: [[ls - 1, -1]], cursor: ls - 1 }
    }
    const z = zoneBefore(m, p)
    const q = z ? z.from : p
    const at = atomBefore(m, q)
    const g = at ? at.from : prev(text, q)
    const changes = cut(m, text, g, q)
    return { changes: changes, cursor: ListEdit.moved(changes, g) }
}

// ⌦ with nothing selected: the character after the cursor, or at the line's end the next line joining it (its mark
// gone with the line break)
function del(m, text, p) {
    const le = lineEnd(text, p)
    const z = zoneAt(m, p)
    const q = z ? z.to : p
    if (q >= le) {
        if (le >= text.length) return null
        const nz = zoneAt(m, le + 1)
        const to = isPrefix(nz) && nz.from === le + 1 ? nz.runs[0].to : le + 1
        return { changes: [[le, -(to - le)]], cursor: p }
    }
    const at = atomAt(m, q)
    const changes = cut(m, text, q, at ? at.to : next(text, q))
    return { changes: changes, cursor: ListEdit.moved(changes, p) }
}

const HEADING = Syntax.HEADING
const QUOTE = Syntax.QUOTE

// Enter with nothing selected: { changes, cursor }. A list goes on (ListEdit.enter: the next item, an empty one ends
// the list), so does a quote, and a heading broken in its middle; a pair open at the break closes before it and opens
// again after it. At the start of a line with text, an empty line goes in above it, the line kept as it is.
function enter(m, text, p) {
    const line = ListEdit.lineAt(text, p)
    const vs = visualStart(m, text, p)
    if (p <= vs && text.slice(vs, line.end).trim() !== "" && vs > line.start)
        return { changes: [[line.start, "\n"]], cursor: p + 1 }
    // Where the line breaks: after the closing marks at the cursor, before the opening ones
    let at = p
    const z = zoneAt(m, p) || zoneBefore(m, p)
    if (z && !isPrefix(z)) {
        at = z.from
        for (const r of z.runs) { if (r.kind === "close") at = r.to; else break }
    }
    const r = ListEdit.enter(text, at)
    if (r && r.remove) {
        const n = r.remove[1] - r.remove[0]
        return { changes: [[r.remove[0], -n]], cursor: at - n }
    }
    let after = r ? r.insert.slice(1) : ""
    const q = line.text.match(QUOTE), h = line.text.match(HEADING)
    if (!r && q) {
        if (!line.text.slice(q[0].length).trim()) return { changes: [[line.start, -q[0].length]], cursor: line.start }
        after = q[0]
    } else if (!r && h && text.slice(at, line.end).trim() !== "" && at > line.start + h[0].length) after = h[0]
    const open = m.spans.filter(s => s.b < at && at < s.c && s.a >= line.start).sort((x, y) => x.a - y.a)
    const closes = open.slice().reverse().map(s => text.slice(s.c, s.d)).join("")
    const opens = open.map(s => text.slice(s.a, s.b)).join("")
    const ins = closes + "\n" + after + opens
    return { changes: [[at, ins]], cursor: at + ins.length }
}

// ⌥⌫ ⌥⌦: where the word before or after p ends (the marks count as punctuation, so they are passed over)
function word(text, p, dir) { return Words.pos(text, p, dir) }
