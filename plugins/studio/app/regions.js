.pragma library
// Linked copies of notes (#5323): a pasted phrase that stays the phrase it was copied from, so four chords drawn once and
// pasted along the song change everywhere when one of them is changed (a DAW's linked clips, aliases or patterns).
//
// A track keeps, besides its notes:
//   patterns: [{ id, len, notes }]   a phrase: its notes from its own beat 0, len its span in beats
//   regions:  [{ id, pattern, start }]  where a pattern is heard; the first of a pattern's in the list is its source
// and its `notes` stay every note heard, the regions' included, so the engine, an export and anything else that reads a
// song plays it as it is with no part of this (engine/docs/protocol.md). In the window each note of such a track says
// whose it is: `r` a region's id, 0 the track's own. The engine leaves `r` out of what it saves, so tag() works it out
// again when a song is opened. A pattern always has two regions or more: one left alone is the track's own notes again.
//
// An edit in the roll comes back as the whole notes (fold): what changed in one region is changed in its pattern, and so in
// every region of it. Pure functions, each returning a new track (the song is never changed in place); regions_test.py
// runs them in node.

var EPS = 1e-6

function vel(n) { return n.vel === undefined ? 100 : n.vel }
// A note's own effect (#5367, notefx.js) is part of it: a copy's note given one has it in every copy
function bare(n) {
    var m = { t: n.t, len: n.len, key: n.key, vel: vel(n) }
    if (n.fx) m.fx = n.fx
    return m
}
// The notes at sel as ⌘C keeps them for a linked paste (pasteLinked's src), each with its effect, so notes that have
// one are found again among the track's (#5367)
function source(notes, sel) { return sel.map(function (i) { return bare(notes[i]) }) }
function tagged(n, r) { var m = bare(n); m.r = r; return m }
// A note's value, the same for the same note however it got its numbers
function sig(t, n) { return Math.round(t * 1e6) + "|" + Math.round(n.len * 1e6) + "|" + n.key + "|" + vel(n) + "|" + (n.fx || 0) }

function byId(list) {
    var out = {}
    for (var i = 0; i < list.length; i++) out[list[i].id] = list[i]
    return out
}
function nextId(list) {
    var id = 1
    for (var i = 0; i < list.length; i++) id = Math.max(id, list[i].id + 1)
    return id
}

function linked(track) { return !!(track && track.regions && track.regions.length) }

// The track with these notes, patterns and regions: the keys left out when nothing is linked, so a song that had
// linked copies and has none now is written as one from before them
function make(track, notes, patterns, regions) {
    var t = Object.assign({}, track)
    if (regions.length) { t.notes = notes; t.patterns = patterns; t.regions = regions }
    else {
        t.notes = notes.map(function (n) { return n.r === undefined ? n : bare(n) })
        delete t.patterns
        delete t.regions
    }
    return t
}

// A region's notes as heard: its pattern's from its start
function expansion(pat, reg) {
    return pat.notes.map(function (n) { var m = tagged(n, reg.id); m.t = reg.start + n.t; return m })
}

// The region whose span holds beat t (the one starting latest, where two overlap), or 0
function regionAt(regions, pats, t) {
    var best = null
    for (var i = 0; i < regions.length; i++) {
        var g = regions[i], p = pats[g.pattern]
        if (p && t >= g.start - EPS && t < g.start + p.len - EPS && (!best || g.start >= best.start)) best = g
    }
    return best ? best.id : 0
}

// A song's track as opened: each note told whose it is, by matching its notes to what its regions play. A region whose
// notes aren't all there (changed or deleted by an older Studio) is unlinked: its notes as they are, the track's own.
function tag(track) {
    if (!linked(track)) return track
    var pats = byId(track.patterns || [])
    var left = {}
    for (var i = 0; i < track.notes.length; i++) {
        var s = sig(track.notes[i].t, track.notes[i])
        left[s] = (left[s] || 0) + 1
    }
    var regions = [], want = {}
    for (i = 0; i < track.regions.length; i++) {
        var g = track.regions[i], p = pats[g.pattern]
        if (!p) continue
        var ex = expansion(p, g), need = {}, whole = true
        for (var j = 0; j < ex.length; j++) { s = sig(ex[j].t, ex[j]); need[s] = (need[s] || 0) + 1 }
        for (s in need) if ((left[s] || 0) < need[s]) whole = false
        if (!whole) continue
        regions.push(g)
        for (j = 0; j < ex.length; j++) {
            s = sig(ex[j].t, ex[j])
            left[s]--
            ;(want[s] = want[s] || []).push(ex[j])
        }
    }
    var notes = []
    for (i = 0; i < track.notes.length; i++) {
        var n = track.notes[i], w = want[sig(n.t, n)]
        notes.push(w && w.length ? w.shift() : tagged(n, 0))
    }
    return tidy(make(track, notes, track.patterns, regions))
}

// How far region g moved, when the edit moved every one of its notes (tagged its) by the same beats and changed nothing
// else in them: a copy dragged or nudged whole. 0 otherwise.
function movedBy(g, pat, notes) {
    if (!pat || !pat.notes.length) return 0
    var mine = notes.filter(function (n) { return n.r === g.id })
    if (mine.length !== pat.notes.length) return 0
    var first = Infinity, pfirst = Infinity
    for (var i = 0; i < mine.length; i++) first = Math.min(first, mine[i].t)
    for (i = 0; i < pat.notes.length; i++) pfirst = Math.min(pfirst, pat.notes[i].t)
    var dt = first - g.start - pfirst
    if (Math.abs(dt) < EPS) return 0
    var want = {}
    for (i = 0; i < pat.notes.length; i++) { var s = sig(pat.notes[i].t, pat.notes[i]); want[s] = (want[s] || 0) + 1 }
    for (i = 0; i < mine.length; i++) {
        s = sig(mine[i].t - g.start - dt, mine[i])
        if (!want[s]) return 0
        want[s]--
    }
    return dt
}

// Patterns with fewer than two regions let go: the one left's notes are the track's own again, as are those of a
// region whose pattern is gone
function tidy(track) {
    if (!linked(track)) return make(track, track.notes, [], [])
    var count = {}
    for (var i = 0; i < track.regions.length; i++) count[track.regions[i].pattern] = (count[track.regions[i].pattern] || 0) + 1
    var pats = track.patterns.filter(function (p) { return count[p.id] >= 2 })
    var keep = byId(pats)
    var regions = track.regions.filter(function (g) { return keep[g.pattern] })
    var alive = byId(regions)
    var notes = track.notes.map(function (n) { return n.r && !alive[n.r] ? tagged(n, 0) : n })
    return make(track, notes, pats, regions)
}

// The roll's edit: notes are the track's notes as the roll left them. A note keeps its region while it starts inside it;
// one dragged out is the track's own. A new note (no `r`) drawn inside a region joins it when join (the pencil); else
// (a recording) it is the track's own. Then each pattern takes what changed in any of its regions: a note added, taken
// away, moved or made longer in one is so in all. A region whose every note was taken away is gone itself (a copy deleted),
// the others as they were; one whose every note moved the same way in time moved itself (a copy moved), its pattern as
// it was. A note put where a region's note was, the same key at the same beat (a recording over it, a paste), takes its
// place in the region rather than taking it out of every copy. The notes keep their order where they can, so the roll's
// selection still points at them.
function fold(track, notes, join) {
    if (!linked(track)) {
        if (!notes.some(function (n) { return n.r !== undefined })) return make(track, notes, [], [])
        return make(track, notes.map(bare), [], [])
    }
    var pats = byId(track.patterns)
    var regionsIn = track.regions.map(function (g) {
        var dt = movedBy(g, pats[g.pattern], notes)
        return dt ? { id: g.id, pattern: g.pattern, start: g.start + dt } : g
    })
    track = Object.assign({}, track, { regions: regionsIn })
    var regs = byId(track.regions)
    // Where a region's note was before the edit (key and beat), unless a note of the track's own was there too
    var place = function (n) { return n.key + "@" + Math.round(n.t * 1e6) }
    var was = {}, own = {}, still = {}
    for (var i = 0; i < track.notes.length; i++) {
        var o = track.notes[i]
        if (o.r) was[place(o)] = o.r
        else own[place(o)] = true
    }
    for (i = 0; i < notes.length; i++) if (notes[i].r) still[place(notes[i]) + "#" + notes[i].r] = true
    // Whose each note is now, and each region's notes from its own start
    var owner = [], now = {}
    for (i = 0; i < track.regions.length; i++) now[track.regions[i].id] = {}
    for (i = 0; i < notes.length; i++) {
        var n = notes[i], r = n.r, at = place(n)
        if (!r && was[at] && !own[at] && regs[was[at]] && !still[at + "#" + was[at]]) r = was[at]
        else if (r === undefined) r = join ? regionAt(track.regions, pats, n.t) : 0
        else if (r !== 0) {
            var g = regs[r]
            if (!g || n.t < g.start - EPS || n.t >= g.start + pats[g.pattern].len - EPS) r = 0
        }
        owner.push(r)
        if (r) now[r][sig(n.t - regs[r].start, n)] = Object.assign(bare(n), { t: n.t - regs[r].start })
    }

    // Each pattern anew: its notes less what any region took away, with what any added
    var gone = {}, patterns = []
    for (i = 0; i < track.patterns.length; i++) {
        var p = track.patterns[i]
        var mine = track.regions.filter(function (x) { return x.pattern === p.id })
        var old = {}
        for (var j = 0; j < p.notes.length; j++) old[sig(p.notes[j].t, p.notes[j])] = true
        var removed = {}, added = {}, addOrder = []
        for (j = 0; j < mine.length; j++) {
            var has = now[mine[j].id], s
            if (p.notes.length && !Object.keys(has).length) { gone[mine[j].id] = true; continue }
            for (s in old) if (!has[s]) removed[s] = true
            for (s in has) if (!old[s] && !added[s]) { added[s] = has[s]; addOrder.push(s) }
        }
        // A note changed takes the place of the one it was, so the pattern keeps its order
        var next = [], k = 0
        for (j = 0; j < p.notes.length; j++) {
            if (!removed[sig(p.notes[j].t, p.notes[j])]) next.push(bare(p.notes[j]))
            else if (k < addOrder.length) next.push(added[addOrder[k++]])
        }
        for (; k < addOrder.length; k++) next.push(added[addOrder[k]])
        patterns.push({ id: p.id, len: p.len, notes: next })
    }
    var regions = track.regions.filter(function (x) { return !gone[x.id] })
    var newPats = byId(patterns)

    // The notes: each kept in its place while its pattern still has it, one its pattern changed taking the place of
    // one it no longer has, the rest at the end
    var out = [], stale = {}, emitted = {}
    for (i = 0; i < regions.length; i++) { stale[regions[i].id] = []; emitted[regions[i].id] = {} }
    var want = {}
    for (i = 0; i < regions.length; i++) {
        var w = {}, pn = newPats[regions[i].pattern].notes
        for (j = 0; j < pn.length; j++) w[sig(pn[j].t, pn[j])] = pn[j]
        want[regions[i].id] = w
    }
    for (i = 0; i < notes.length; i++) {
        r = owner[i]
        if (!r || !want[r]) { out.push(tagged(notes[i], 0)); continue }
        s = sig(notes[i].t - regs[r].start, notes[i])
        if (want[r][s] && !emitted[r][s]) { emitted[r][s] = true; out.push(tagged(notes[i], r)) }
        else { stale[r].push(out.length); out.push(null) }
    }
    var tail = []
    for (i = 0; i < regions.length; i++) {
        g = regions[i]
        var missing = expansion(newPats[g.pattern], g).filter(function (m) {
            var k = sig(m.t - g.start, m)
            if (emitted[g.id][k]) return false
            emitted[g.id][k] = true
            return true
        })
        for (j = 0; j < missing.length; j++) {
            if (j < stale[g.id].length) out[stale[g.id][j]] = missing[j]
            else tail.push(missing[j])
        }
    }
    out = out.filter(function (x) { return x !== null }).concat(tail)
    return tidy(make(track, out, patterns, regions))
}

// A pattern's span from how far its notes reach: whole beats (a bar's hi-hats ending on its last 16th still span the
// bar), or the grid's steps for a phrase shorter than a beat
function spanOf(end, grid) {
    var g = end >= 1 - EPS ? 1 : Math.max(grid || 0.25, EPS)
    return Math.max(g, Math.ceil(end / g - EPS) * g)
}

// The notes ⌘V pastes as a linked copy at beat `at`, the copy's notes selected: { track, sel, link } (link: the
// pattern's uid, for the next ⌘V of the same notes), { error } when the copy can't go there (over another region of the
// same pattern, which would double its notes; past the song's end, `beats`), or null when they can't be linked and are
// pasted as a copy of their own (another track's notes, notes since changed or gone, or part of a region). clip: { notes,
// track, src, link } as the roll keeps what ⌘C copied (src: the notes as they were on the track). The first linked paste
// of the track's own notes makes them a pattern, where they are its source; its span reaches as far as they do, rounded
// up to the grid. A pattern's uid is its own across songs and undo, where ids come again.
function pasteLinked(track, clip, at, grid, beats) {
    if (!clip || !track || clip.track !== track.id || !clip.src || !clip.src.length) return null
    var notes = track.notes.map(function (n) { return n.r === undefined ? tagged(n, 0) : n })
    var patterns = (track.patterns || []).slice(), regions = (track.regions || []).slice()
    var pats = byId(patterns)
    var pat = clip.link ? patterns.find(function (p) { return p.uid === clip.link }) || null : null
    at = Math.max(0, at)
    // Where a copy can't go: past the song's end, or where its notes would sound over another copy's of the same
    // pattern (by the notes' own reach, not the span, so copies may follow each other at the phrase's length)
    var room = function (p, start) {
        var lo = Infinity, end = 0
        for (var i = 0; i < p.notes.length; i++) {
            lo = Math.min(lo, p.notes[i].t)
            end = Math.max(end, p.notes[i].t + p.notes[i].len)
        }
        if (beats !== undefined && start + end > beats + EPS) return "No room for the copy before the song's end"
        for (i = 0; i < regions.length; i++) {
            var o = regions[i]
            if (o.pattern === p.id && o.start + lo < start + end - EPS && start + lo < o.start + end - EPS)
                return "A linked copy can't overlap another of the same notes"
        }
        return ""
    }
    if (!pat) {
        // The notes copied, found on the track
        var used = {}, found = []
        for (var i = 0; i < clip.src.length; i++) {
            var s = sig(clip.src[i].t, clip.src[i]), at2 = -1
            for (var j = 0; j < notes.length && at2 < 0; j++) if (!used[j] && sig(notes[j].t, notes[j]) === s) at2 = j
            if (at2 < 0) return null
            used[at2] = true
            found.push(at2)
        }
        var r = notes[found[0]].r
        for (i = 1; i < found.length; i++) if (notes[found[i]].r !== r) return null
        if (r) {
            // A whole region's notes: its pattern
            var reg = byId(regions)[r]
            if (!reg || pats[reg.pattern].notes.length !== found.length) return null
            pat = pats[reg.pattern]
        } else {
            // Over its own notes, nothing is made: the same checks as a copy's, the source not yet there
            var first0 = Infinity, end0 = 0
            for (i = 0; i < found.length; i++) first0 = Math.min(first0, notes[found[i]].t)
            for (i = 0; i < found.length; i++) end0 = Math.max(end0, notes[found[i]].t - first0 + notes[found[i]].len)
            if (at < first0 + end0 - EPS && first0 < at + end0 - EPS) return { error: "A linked copy can't overlap another of the same notes" }
            // The track's own: a pattern now, its first region where they are
            var first = Infinity, end = 0
            for (i = 0; i < found.length; i++) first = Math.min(first, notes[found[i]].t)
            var pn = found.map(function (k) { var m = bare(notes[k]); m.t -= first; end = Math.max(end, m.t + m.len); return m })
            pat = { id: nextId(patterns), uid: Date.now().toString(36) + Math.random().toString(36).slice(2, 8),
                    len: spanOf(end, grid), notes: pn }
            patterns.push(pat)
            var src = { id: nextId(regions), pattern: pat.id, start: first }
            regions.push(src)
            notes = notes.slice()
            for (i = 0; i < found.length; i++) notes[found[i]] = tagged(notes[found[i]], src.id)
        }
    }
    var why = room(pat, at)
    if (why) return { error: why }
    var copy = { id: nextId(regions), pattern: pat.id, start: at }
    regions.push(copy)
    var add = expansion(pat, copy)
    // A note of the track's own already where the copy puts the same is replaced, not doubled (as select.js paste)
    var keep = notes.filter(function (n) {
        return n.r || !add.some(function (a) { return a.key === n.key && Math.abs(a.t - n.t) < EPS })
    })
    var sel = []
    for (i = 0; i < add.length; i++) sel.push(keep.length + i)
    return { track: make(track, keep.concat(add), patterns, regions), sel: sel, link: pat.uid || null }
}

// Regions made the track's own notes (Unlink): heard as they were, changed from now on by themselves
function unlink(track, ids) {
    if (!linked(track)) return track
    var regions = track.regions.filter(function (g) { return ids.indexOf(g.id) < 0 })
    var notes = track.notes.map(function (n) { return n.r && ids.indexOf(n.r) >= 0 ? tagged(n, 0) : n })
    return tidy(make(track, notes, track.patterns, regions))
}

// A region and its notes taken away; the others as they were (the source gone, the next one is it)
function remove(track, id) {
    if (!linked(track)) return track
    var regions = track.regions.filter(function (g) { return g.id !== id })
    var notes = track.notes.filter(function (n) { return n.r !== id })
    return tidy(make(track, notes, track.patterns, regions))
}

// The regions the selected notes are in (Unlink's key)
function ofNotes(notes, sel) {
    var out = []
    for (var i = 0; i < sel.length; i++) {
        var n = notes[sel[i]]
        if (n && n.r && out.indexOf(n.r) < 0) out.push(n.r)
    }
    return out
}

// What the roll draws: each region's span, its pattern's letter (A, B… in the patterns' order) and whether it is its
// source (the pattern's first region)
function spans(track) {
    if (!linked(track)) return []
    var pats = byId(track.patterns), seen = {}, out = []
    for (var i = 0; i < track.regions.length; i++) {
        var g = track.regions[i], p = pats[g.pattern]
        if (!p) continue
        var k = track.patterns.indexOf(p)
        out.push({ id: g.id, pattern: p.id, start: g.start, len: p.len, source: !seen[p.id],
                   label: String.fromCharCode(65 + k % 26), keys: p.notes.map(function (n) { return n.key }) })
        seen[p.id] = true
    }
    return out
}

// The region's notes' indices (a click on its tab selects them)
function notesOf(notes, id) {
    var out = []
    for (var i = 0; i < notes.length; i++) if (notes[i].r === id) out.push(i)
    return out
}
