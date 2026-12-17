.pragma library
// An audio track's clips (#5318), as the song keeps them (engine/docs/protocol.md): { file, start, offset, len }, start in
// beats, offset and len in seconds into the file. Each function returns a new list (the song is never changed in place)
// and keeps it sorted by start, its clips never overlapping: a clip put down over others cuts them, as a take recorded
// over part of another replaces that part, so two never sound at once by accident.

// The shortest piece a split or a cut leaves: less is dropped
const MIN_SECS = 0.01
// A clip's own gain in dB (#5319; `gain`, left out at 0): the engine's range (clips.rs GAIN_MIN_DB, GAIN_MAX_DB), and
// the peak Normalize brings a clip to
const GAIN_MIN = -60
const GAIN_MAX = 24
const NORMALIZE_DB = -1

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

// ---- A clip's own gain (#5319): kept in dB to a tenth, 0 (as recorded) as no key at all, so a song without gains
// changes nothing

function gainOf(c) { return c && isFinite(c.gain) ? c.gain : 0 }
function factor(db) { return Math.pow(10, db / 20) }
function clampGain(db) { return Math.round(Math.max(GAIN_MIN, Math.min(GAIN_MAX, db)) * 10) / 10 }

// Clip i at `db`: a new list
function setGain(clips, i, db) {
    const out = clips.slice()
    const c = Object.assign({}, clips[i])
    const g = clampGain(db)
    if (g === 0) delete c.gain
    else c.gain = g
    out[i] = c
    return out
}

// The loudest sample of clip c, 0–1, from its file's waveform (the engine's peaks event: the loudest of every `every`
// seconds), its own stretch of the file only; -1 when it isn't known yet. A stretch at its edges counts whole, so it
// may be a hair louder than the clip, never quieter: a clip normalized by it never goes past its target.
function peakOf(c, wave) {
    if (!c || !wave || !wave.peaks || !(wave.every > 0)) return -1
    const i0 = Math.max(0, Math.floor(c.offset / wave.every))
    const i1 = Math.min(wave.peaks.length, Math.ceil((c.offset + c.len) / wave.every))
    let p = 0
    for (let j = i0; j < i1; j++) p = Math.max(p, wave.peaks[j])
    return p
}

// The gain that brings a clip whose loudest sample is `peak` to NORMALIZE_DB; null for silence or an unknown peak
function normalizeGain(peak) {
    if (!(peak > 0)) return null
    // Down to a tenth, not to the nearest: the peak lands on the target or just under it, never over
    return clampGain(Math.floor((NORMALIZE_DB - 20 * Math.log10(peak)) * 10 + 1e-9) / 10)
}

// A gain as the handle shows it: +3.0 dB, −6.5 dB, 0 dB
function gainText(db) {
    const g = Math.round(db * 10) / 10
    if (g === 0) return "0 dB"
    return (g > 0 ? "+" : "−") + Math.abs(g).toFixed(1) + " dB"
}
