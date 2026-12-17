.pragma library
.import "clips.js" as Clips
.import "regions.js" as Regions
// A song's sections (#5329): Intro, Verse, Chorus… as named spans over the timeline, the song's frame. The song keeps
// them as `sections: [{ name, start, len }]` (beats, sorted by start, never overlapping; gaps allowed), which the engine
// keeps without reading (engine/docs/protocol.md). A section is a marker: renaming, stretching or deleting one moves no
// note. Moving one moves what is in it, on every track (the notes that start in it, an audio track's clips, cut at its
// edges), to another place between sections, the rest closing up behind it and making room ahead of it; Duplicate puts
// a copy of what is in it there, the song growing by its length. Both are one time map applied to the whole song.
// Pure functions, each returning a new song or list (nothing changed in place); sections_test.py runs them in node.

var EPS = 1e-6

// A new song's frame, in bars: the shape most songs start from, changed as the song finds its own
var FRAME = [["Intro", 4], ["Verse", 8], ["Chorus", 8], ["Verse", 8], ["Chorus", 8], ["Outro", 4]]
// The names the menu offers for a new section, the first not yet in the song first
var NAMES = ["Intro", "Verse", "Pre-chorus", "Chorus", "Bridge", "Solo", "Break", "Outro"]

function frame(beatsPerBar) {
    var out = [], at = 0
    for (var i = 0; i < FRAME.length; i++) {
        out.push({ name: FRAME[i][0], start: at, len: FRAME[i][1] * beatsPerBar })
        at += FRAME[i][1] * beatsPerBar
    }
    return out
}
// The frame's length in bars, the new song's
function frameBars() { var b = 0; for (var i = 0; i < FRAME.length; i++) b += FRAME[i][1]; return b }

function list(p) { return p && p.sections ? p.sections : [] }
function sorted(l) { return l.slice().sort(function (a, b) { return a.start - b.start }) }
function end(s) { return s.start + s.len }
function songBeats(p) { return p.bars * p.beatsPerBar }

// The song with these sections: the key left out with none, so an old song whose sections all went is as it was
function withSections(p, l) {
    var q = Object.assign({}, p)
    if (l.length) q.sections = sorted(l)
    else delete q.sections
    return q
}

// The section holding beat b, or -1
function at(l, b) {
    for (var i = 0; i < l.length; i++) if (b >= l[i].start - EPS && b < end(l[i]) - EPS) return i
    return -1
}

// A section's colour's place on the wheel (TrackColors' ids, whose first six are sixths of it): the same name the same
// colour (both choruses alike), the frame's names far apart from each other, another name by its letters
var HUES = ["Intro", "Verse", "Chorus", "Bridge", "Outro", "Pre-chorus", "Solo", "Break"]
function hueOf(name) {
    var k = HUES.indexOf(name)
    if (k >= 0) return k
    var h = 0
    for (var i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) % 997
    return HUES.length + h % 12
}

// ---- Markers only: nothing else in the song changes

function rename(p, i, name) {
    var l = list(p).slice()
    name = String(name || "").trim()
    if (!l[i] || !name || name === l[i].name) return null
    l[i] = Object.assign({}, l[i], { name: name.slice(0, 40) })
    return withSections(p, l)
}

function remove(p, i) {
    var l = list(p).slice()
    if (!l[i]) return null
    l.splice(i, 1)
    return withSections(p, l)
}

// Section i's edges dragged to start and finish (beats, put on bars), at least a bar long: the start kept after the
// section before, the end, dragged past the next section's start, making room there: everything
// from there on later by as many bars, the song longer. Shorter, the section only ends sooner. null when nothing changes.
function stretch(p, i, start, finish) {
    var l = sorted(list(p)), s = l[i]
    if (!s) return null
    var bar = p.beatsPerBar
    var lo = i > 0 ? end(l[i - 1]) : 0
    var last = i === l.length - 1
    start = Math.max(lo, Math.min(Math.round(start / bar) * bar, end(s) - bar))
    finish = Math.max(Math.round(finish / bar) * bar, start + bar)
    if (Math.abs(start - s.start) < EPS && Math.abs(finish - end(s)) < EPS) return null
    // The last section has nothing after it to make room for: past the song's end the song grows to hold it (when it
    // fit before; one already past a song made shorter only moves its marker)
    var q = p
    if (!last && finish > l[i + 1].start + EPS) q = insert(p, l[i + 1].start, finish - l[i + 1].start)
    else if (last && finish > songBeats(p) + EPS && end(s) <= songBeats(p) + EPS)
        q = Object.assign({}, p, { bars: Math.ceil(finish / bar - EPS) })
    l = sorted(list(q))
    l[i] = Object.assign({}, l[i], { start: start, len: finish - start })
    return withSections(q, l)
}

// A new section at bar b (a beat), up to 8 bars, as far as the next section or the song's end; null without a bar of
// room there. Its name the first of NAMES the song hasn't, else the last one before it again.
function add(p, b) {
    var l = sorted(list(p)), bar = p.beatsPerBar
    var start = Math.max(0, Math.floor(b / bar + EPS) * bar)
    if (at(l, start) >= 0) return null
    var stop = songBeats(p)
    for (var i = 0; i < l.length; i++) if (l[i].start > start + EPS) { stop = Math.min(stop, l[i].start); break }
    var len = Math.min(8 * bar, stop - start)
    if (len < bar - EPS) return null
    var have = l.map(function (s) { return s.name })
    var name = NAMES.filter(function (x) { return have.indexOf(x) < 0 })[0] || "Section"
    return withSections(p, l.concat([{ name: name, start: start, len: len }]))
}

// A new section of 8 bars right after section i, the ones after it and what is in them 8 bars later (the menu's Add
// Section After)
function insertAfter(p, i) {
    var l = sorted(list(p))
    if (!l[i]) return null
    var B = end(l[i])
    return add(insert(p, B, 8 * p.beatsPerBar), B)
}

// The song's own keys a drag shows its sections from, as the change would leave them: no tracks, so it is cheap on
// each step of a drag
function bare(p) {
    return { bars: p.bars, beatsPerBar: p.beatsPerBar, tempo: p.tempo, loopStart: 0, loopEnd: 0, sections: list(p), tracks: [] }
}

// The section the loop is round, or -1
function looped(p) {
    var l = list(p)
    if (!(p.loopEnd > p.loopStart + EPS)) return -1
    for (var i = 0; i < l.length; i++) if (Math.abs(l[i].start - p.loopStart) < EPS && Math.abs(end(l[i]) - p.loopEnd) < EPS) return i
    return -1
}

// ---- Moving time: the whole song through one map

// Where section i may be moved: the beat nearest `beat` where it would start, in the song as the move leaves it, at a
// place no other section is cut at (another's start or end, or a bar between sections) and not past the song's end.
// Its own start is one of them (no move).
function nearest(p, i, beat) {
    var l = sorted(list(p)), s = l[i], bar = p.beatsPerBar
    if (!s) return -1
    var best = s.start, bestD = Infinity
    for (var b = 0; b <= songBeats(p) - s.len + EPS; b += bar) {
        // b in the song as it is: before the section, or after it by its length
        var orig = b < s.start - EPS ? b : b + s.len
        if (Math.abs(b - s.start) < EPS) orig = s.start
        if (cutsAnother(l, i, orig)) continue
        if (Math.abs(b - beat) < bestD - EPS) { bestD = Math.abs(b - beat); best = b }
    }
    return best
}

// Where a copy of section i may go: the bar nearest `beat` no section is cut at (its own included), up to the song's end
function nearestCopy(p, i, beat) {
    var l = sorted(list(p)), bar = p.beatsPerBar
    if (!l[i]) return -1
    var best = end(l[i]), bestD = Infinity
    for (var b = 0; b <= songBeats(p) + EPS; b += bar) {
        if (cutsAnother(l, -1, b)) continue
        if (Math.abs(b - beat) < bestD - EPS) { bestD = Math.abs(b - beat); best = b }
    }
    return best
}

function cutsAnother(l, i, b) {
    for (var k = 0; k < l.length; k++) if (k !== i && b > l[k].start + EPS && b < end(l[k]) - EPS) return true
    return false
}

// Where everything goes when section sec moves to start at `to` (nearest()): a beat's new place
function moveMap(sec, to) {
    var s = sec.start, e = end(sec), L = sec.len
    // `to` in the song as it is: before the section, or after it by its length
    var B = to < s ? to : to + L
    return function (t) {
        if (B <= s) {
            if (t >= B - EPS && t < s - EPS) return t + L
            if (t >= s - EPS && t < e - EPS) return t - s + B
        } else {
            if (t >= e - EPS && t < B - EPS) return t - L
            if (t >= s - EPS && t < e - EPS) return t - s + (B - L)
        }
        return t
    }
}

// The song with what is in [s, s+len) moved to start at `to` (a beat in the song with it taken out: nearest()). Every
// track's notes that start in it, the clips in it (cut at its edges and at the place it goes), the sections and a loop
// that was a section's span move along; the song's length stays.
function move(p, i, to) {
    var l = sorted(list(p)), sec = l[i]
    if (!sec || Math.abs(to - sec.start) < EPS) return null
    var B = to < sec.start ? to : to + sec.len
    return remap(p, moveMap(sec, to), [sec.start, end(sec), B], null)
}

// A copy of what is in section i put at beat B (a place no section is cut at, nearestCopy()), everything from there on
// later by its length, the song longer by it: the copied notes the track's own (not linked to the ones they came
// from), the copy named as the section
function duplicate(p, i, B) {
    var l = sorted(list(p)), sec = l[i]
    if (!sec) return null
    var L = sec.len
    var map = function (t) { return t >= B - EPS ? t + L : t }
    return remap(p, map, [sec.start, end(sec), B], { s: sec.start, e: end(sec), at: B, name: sec.name, len: L })
}

// Time from beat B on moved later by L (a section stretched past the next one's start makes room so): the song longer
function insert(p, B, L) {
    return remap(p, function (t) { return t >= B - EPS ? t + L : t }, [B], { s: B, e: B, at: B, len: L, empty: true })
}

// The whole song through map (a beat → where it goes), the clips cut first at `cuts` so no clip spans two places that
// go different ways. copy: { s, e, at, name, len } also puts what is in [s, e) at `at` (as it was before the map), the
// song growing by len.
function remap(p, map, cuts, copy) {
    var q = Object.assign({}, p)
    var grow = copy ? copy.len : 0
    q.tracks = p.tracks.map(function (t) { return remapTrack(t, map, cuts, copy, p.tempo) })
    var l = sorted(list(p))
    var moved = l.map(function (x) { return Object.assign({}, x, { start: map(x.start) }) })
    if (copy && !copy.empty) moved.push({ name: copy.name, start: copy.at, len: copy.len })
    // A loop that was a section's span is still that section's
    if (p.loopEnd > p.loopStart + EPS) {
        var k = looped(p)
        if (k >= 0) { q.loopStart = moved[k].start; q.loopEnd = moved[k].start + l[k].len }
        else if (grow) { q.loopStart = map(p.loopStart); q.loopEnd = p.loopEnd >= copy.at - EPS ? p.loopEnd + grow : p.loopEnd }
    }
    if (grow) q.bars = p.bars + Math.ceil(grow / p.beatsPerBar - EPS)
    return withSections(q, moved)
}

function remapTrack(t, map, cuts, copy, tempo) {
    var o = Object.assign({}, t)
    var inCopy = function (x) { return copy && !copy.empty && x >= copy.s - EPS && x < copy.e - EPS }
    if (t.notes && t.notes.length) {
        var linked = Regions.linked(t)
        var notes = t.notes.map(function (n) { return Object.assign({}, n, { t: map(n.t) }) })
        for (var i = 0; i < t.notes.length; i++) {
            if (!inCopy(t.notes[i].t)) continue
            var c = Object.assign({}, t.notes[i], { t: t.notes[i].t - copy.s + copy.at })
            if (linked) c.r = 0
            else delete c.r
            notes.push(c)
        }
        o.notes = notes
        if (linked) o = remapRegions(t, o, map)
    }
    if (t.clips && t.clips.length) {
        var clips = t.clips
        for (i = 0; i < cuts.length; i++) {
            var k = Clips.at(clips, cuts[i], tempo)
            if (k >= 0) clips = Clips.split(clips, k, cuts[i], tempo) || clips
        }
        var out = clips.map(function (x) { return Object.assign({}, x, { start: map(x.start) }) })
        for (i = 0; i < clips.length; i++)
            if (inCopy(clips[i].start)) out.push(Object.assign({}, clips[i], { start: clips[i].start - copy.s + copy.at }))
        o.clips = Clips.sorted(out)
    }
    return o
}

// A track's linked copies (regions.js) through the map: a region whose notes all moved as its start did moves with
// them; one the map pulled apart (it reached over a section's edge) is unlinked, its notes the track's own where they went
function remapRegions(t, o, map) {
    var broken = []
    var regions = t.regions.map(function (g) {
        var dt = map(g.start) - g.start
        for (var i = 0; i < t.notes.length; i++)
            if (t.notes[i].r === g.id && Math.abs(o.notes[i].t - t.notes[i].t - dt) > EPS) { broken.push(g.id); break }
        return Object.assign({}, g, { start: g.start + dt })
    })
    o.regions = regions
    return broken.length ? Regions.unlink(o, broken) : o
}
