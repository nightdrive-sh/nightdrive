.pragma library
// An audio track's clips (#5318), as the song keeps them (engine/docs/protocol.md): { file, start, offset, len }, start in
// beats, offset and len in seconds into the file. Each function returns a new list (the song is never changed in place)
// and keeps it sorted by start, its clips never overlapping: a clip put down over others cuts them, as a take recorded
// over part of another replaces that part, so two never sound at once by accident.

// The shortest piece a split or a cut leaves: less is dropped
const MIN_SECS = 0.01

function bps(tempo) { return Math.max(20, Math.min(400, tempo || 110)) / 60 }
// Where a clip ends, in beats: the same sum as the engine's (clips.rs), so a split's two pieces meet exactly
function end(c, tempo) { return c.start + c.len * bps(tempo) }
function sorted(list) { return list.slice().sort((a, b) => a.start - b.start) }

// The clip at beat b, or -1
function at(clips, b, tempo) {
    for (let i = clips.length - 1; i >= 0; i--) if (b >= clips[i].start && b < end(clips[i], tempo)) return i
    return -1
}

// Clip i cut in two at beat b: the second piece starts there, that much further into the file. null when b isn't
// inside it by at least MIN_SECS on both sides. The pieces play exactly as the whole (the engine fades no edge where
// one piece goes on in the next).
function split(clips, i, b, tempo) {
    const c = clips[i]
    if (!c) return null
    const t = (b - c.start) / bps(tempo)
    if (t < MIN_SECS || c.len - t < MIN_SECS) return null
    const a = Object.assign({}, c, { len: t })
    const second = Object.assign({}, c, { start: end(a, tempo), offset: c.offset + t, len: c.len - t })
    const out = clips.slice()
    out.splice(i, 1, a, second)
    return sorted(out)
}

// The others with clip's span [start, end) cut out of them: pieces left of it and right of it stay
function cutOut(others, clip, tempo) {
    const s = clip.start, e = end(clip, tempo), k = bps(tempo)
    const out = []
    for (const o of others) {
        const os = o.start, oe = end(o, tempo)
        if (oe <= s || os >= e) { out.push(o); continue }
        if (os < s && (s - os) / k >= MIN_SECS) out.push(Object.assign({}, o, { len: (s - os) / k }))
        if (oe > e && (oe - e) / k >= MIN_SECS) {
            const skip = (e - os) / k
            out.push(Object.assign({}, o, { start: e, offset: o.offset + skip, len: o.len - skip }))
        }
    }
    return out
}

// clip put down among clips: what it covers of the others is cut away
function place(clips, clip, tempo) { return sorted(cutOut(clips, clip, tempo).concat([clip])) }

// Clip i moved to start at beat b (not before the song's start), over whatever is there
function move(clips, i, b, tempo) {
    const c = Object.assign({}, clips[i], { start: Math.max(0, b) })
    const others = clips.slice()
    others.splice(i, 1)
    return place(others, c, tempo)
}

// The clips at a new tempo: each keeps its start in beats, but one that went on from the piece before it (a split: the
// same file, starting where that one ended and as far into the file) is moved to meet that piece's new end, so a take
// cut in two still plays as it did whole rather than pulling apart (slower) or doubling (faster)
function retime(clips, from, to) {
    const list = sorted(clips)
    const out = []
    for (let i = 0; i < list.length; i++) {
        const c = Object.assign({}, list[i])
        const prev = i > 0 ? list[i - 1] : null
        const joined = prev && prev.file === c.file && Math.abs(end(prev, from) - c.start) < 1e-6
                       && Math.abs(prev.offset + prev.len - c.offset) < 1e-6
        if (joined) c.start = end(out[i - 1], to)
        out.push(c)
    }
    return out
}

function remove(clips, i) { const out = clips.slice(); out.splice(i, 1); return out }

// The engine's recorded event as a clip: its file relative to the songs' folder, and no further than `limit` beats
// (the loop's end, or the song's: a take that went on as the loop came round is its first pass, the file keeping the
// rest). null when nothing of it is left.
function fromTake(m, folder, limit, tempo) {
    if (!m || !(m.len > 0)) return null
    const file = m.path.indexOf(folder + "/") === 0 ? m.path.slice(folder.length + 1) : m.path
    const len = limit > m.start ? Math.min(m.len, (limit - m.start) / bps(tempo)) : 0
    return len >= MIN_SECS ? { file: file, start: m.start, offset: 0, len: len } : null
}

// A file name's own part: what a take's file is called after (no folders, no characters a file name can't have)
function safe(name) { return String(name || "").replace(/[\/\\\0]/g, "-").replace(/^\.+/, "").trim() || "Take" }
