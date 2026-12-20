.pragma library

// A drum track's pieces on the Mixer page (#5431): each sound of its kit (the kick, the snare, a hat …) in a narrow
// column of its own beside the track's, with a Volume in dB and a Pan, kept in the song as the track's `pieces` (only
// those turned: engine/docs/protocol.md). The drum machines (808, 909, Lo-fi) show every sound they have; a SoundFont
// kit has dozens, so it shows those the song plays (and any turned), named as General MIDI names them.

// A piece's Volume as far as it goes either way, in dB: the engine's pieces.rs has the same (+4: a SoundFont channel's top)
const MIN_DB = -30
const MAX_DB = 4

// Its two knobs, in mix.js's shape, so a column shows and sets them as a track's
const LIST = [
    { k: "gain", label: "Volume", reset: 0, min: MIN_DB, max: MAX_DB },
    { k: "pan", label: "Pan", reset: 0, min: -1, max: 1, centred: true }
]

// Left to right as a kit is set up: kick and snare first, the hats, the toms low to high, the cymbals last (every key
// the drum machines sound: drums.rs's hit_of)
const ORDER = [35, 36, 38, 40, 37, 39, 42, 44, 46, 41, 43, 45, 47, 48, 50, 56, 51, 59, 53, 49, 57, 52, 55]
// What the drum machines play (drums.rs's ROWS)
const MACHINE = [36, 38, 37, 39, 42, 46, 45, 47, 50, 56, 51, 49]

// General MIDI's percussion names, 35–81, kept short for a narrow column
const GM = {
    35: "Kick 2", 36: "Kick", 37: "Rim", 38: "Snare", 39: "Clap", 40: "Snare 2", 41: "Floor tom 2", 42: "Closed hat",
    43: "Floor tom", 44: "Pedal hat", 45: "Low tom", 46: "Open hat", 47: "Mid tom 2", 48: "Mid tom", 49: "Crash",
    50: "High tom", 51: "Ride", 52: "China", 53: "Ride bell", 54: "Tambourine", 55: "Splash", 56: "Cowbell",
    57: "Crash 2", 58: "Vibraslap", 59: "Ride 2", 60: "High bongo", 61: "Low bongo", 62: "Conga mute", 63: "Conga",
    64: "Low conga", 65: "High timbale", 66: "Low timbale", 67: "High agogo", 68: "Low agogo", 69: "Cabasa",
    70: "Maracas", 71: "Whistle", 72: "Long whistle", 73: "Guiro", 74: "Long guiro", 75: "Claves", 76: "Wood block",
    77: "Low block", 78: "Cuica mute", 79: "Cuica", 80: "Triangle mute", 81: "Triangle"
}

function name(key, rows) {
    for (const r of rows || []) if (r.key === key) return r.name
    return GM[key] || "Key " + key
}

// The pieces a track shows, in order: [{ key, name }]. `rows` are the engine's drum rows (the roll's names).
function list(track, rows) {
    if (!track || track.kind !== "drums") return []
    const keys = {}
    // A drum machine sounds only the keys ORDER has: another one played is silent there, so it has no column
    const machine = String(track.kit || "").indexOf("gm:") !== 0
    if (machine) for (const k of MACHINE) keys[k] = true
    for (const n of track.notes || []) if (!machine || ORDER.indexOf(n.key) >= 0) keys[n.key] = true
    for (const p of track.pieces || []) keys[p.key] = true
    const rank = k => { const i = ORDER.indexOf(k); return i < 0 ? ORDER.length + k : i }
    return Object.keys(keys).map(Number).sort((a, b) => rank(a) - rank(b)).map(k => ({ key: k, name: name(k, rows) }))
}

// A piece's Volume and Pan as the song has them, at 0 when it hasn't
function get(track, key) {
    const p = (track && track.pieces || []).find(x => x.key === key)
    return { gain: p && typeof p.gain === "number" ? p.gain : 0, pan: p && typeof p.pan === "number" ? p.pan : 0 }
}

// A track's pieces with key's changed: a new list (the song's isn't changed in place), sorted by key, and one back at
// 0 dB and centred left out, so a kit set back is written as one never turned
function set(pieces, key, changes) {
    const out = (pieces || []).filter(p => p.key !== key)
    const p = Object.assign(get({ pieces: pieces }, key), changes)
    const q = { key: key }
    if (Math.abs(p.gain) > 0.001) q.gain = Math.max(MIN_DB, Math.min(MAX_DB, p.gain))
    if (Math.abs(p.pan) > 0.001) q.pan = Math.max(-1, Math.min(1, p.pan))
    if (q.gain !== undefined || q.pan !== undefined) out.push(q)
    return out.sort((a, b) => a.key - b.key)
}

// What a knob shows in its middle: Volume in dB (a tenth under 10; its tip says "dB"), Pan as the track's
function shown(k, v) {
    if (k === "pan") {
        if (Math.abs(v) < 0.005) return "C"
        return (v < 0 ? "L" : "R") + Math.round(Math.abs(v) * 100)
    }
    const r = Math.abs(v) < 10 ? Math.round(v * 10) / 10 : Math.round(v)
    if (r === 0) return "0"
    return (r > 0 ? "+" : "−") + Math.abs(r)
}

// The key a drum note is kept on (#5379): the row whose piece the played key sounds as, by the engine's drumKeys (a
// pad's 43 plays a low tom: Low tom's 45), so every drum note recorded or opened has a row to be seen, picked and
// deleted in. -1: a key with no row's sound, which isn't recorded (a SoundFont kit's tambourine would be a note no row
// shows). An engine too old to say (no map) keeps every key as played.
function rowKey(key, map) {
    if (!map || !Object.keys(map).length) return key
    const r = map[String(key)]
    return r === undefined ? -1 : r
}

// A drum track's notes moved onto their rows' keys (rowKey), as a song is opened: one on a key with no row stays as it
// is. A moved note that lands where its row already has one at the same time is left out, the note that was there kept
// as it is (its velocity and length were picked on that row); notes that don't move are never left out. The same array
// when nothing moved, so an old song that needs nothing isn't changed.
function rowNotes(notes, map) {
    const target = n => { const k = rowKey(n.key, map); return k < 0 ? n.key : k }
    const at = {}
    for (const n of notes) if (target(n) === n.key) at[n.key + "@" + n.t] = true
    let moved = false
    const out = []
    for (const n of notes) {
        const k = target(n)
        if (k === n.key) { out.push(n); continue }
        moved = true
        const id = k + "@" + n.t
        if (at[id]) continue
        at[id] = true
        out.push(Object.assign({}, n, { key: k }))
    }
    return moved ? out : notes
}
