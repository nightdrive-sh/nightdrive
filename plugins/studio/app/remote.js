.pragma library
.import "synthrows.js" as Rows
.import "presets.js" as Presets
.import "fm_presets.js" as FmPresets
.import "effects.js" as Effects
.import "mix.js" as Mix

// The control surface's words (#5726, RemoteControl.qml): what an iPad in Companion is told of the song, and what it
// asks made into changes for Song.qml. Pure, so a test reads it without a window. Everything asked is checked here: a
// change names its track by id and an effect by its place and type, so one that comes late never lands on another
// track or effect, and `era` (Song.era) holds it to the song it was made for. The messages: config/companion/protocol.md.

const MASTER = "master"                     // the master's chain, where a track's id goes
const OCTAVES = 3
// The window's buttons it may press (Recorder.button's names). Undo and redo change the song, so they need its era
const TRANSPORT = ["play", "stop", "restart", "record", "punch", "click"]
const HISTORY = ["undo", "redo"]
const MOST = 64                             // changes in one message: ten fingers need far fewer

// ---- What it is told

// The song in parts, each sent again only when it changed. No notes: a song's are most of it, and nothing here shows them
function parts(p, picked, engine, transport, undo, redo) {
    if (!p) return { song: null, tracks: [], picked: null, sound: null, effects: [], master: [], transport: transport,
                     instruments: instruments(engine) }
    const t = p.tracks[Math.min(picked, p.tracks.length - 1)] || null
    return {
        song: { name: p.name, tempo: p.tempo, bars: p.bars, beatsPerBar: p.beatsPerBar, undo: undo, redo: redo },
        tracks: p.tracks.map(x => ({ id: x.id, name: x.name, kind: x.kind, volume: x.volume, pan: x.pan,
                                     mute: !!x.mute, solo: !!x.solo })),
        picked: t ? t.id : null,
        sound: sound(t),
        effects: t && t.effects || [],
        master: p.effects || [],
        transport: transport,
        instruments: instruments(engine)
    }
}
function instruments(engine) { return { kits: engine.kits || [], programs: engine.programs || [] } }
// The picked track's sound: only its kind's own settings, as a track keeps the others' too
function sound(t) {
    if (!t) return null
    const o = { track: t.id, kind: t.kind }
    if (t.kind === "synth") o.synth = t.synth || {}
    else if (t.kind === "fm") o.fm = FmPresets.full(t.fm || {})
    else if (t.kind === "sampled") { o.program = t.program; o.sound = t.sound || {} }
    else if (t.kind === "drums") o.kit = t.kit
    return o
}

// ---- What it asks

function number(v, min, max) { return typeof v === "number" && isFinite(v) ? Math.max(min, Math.min(max, v)) : undefined }
// A synth's or FM synth's control: a knob, the octave or mono
function control(k, v) {
    if (k === "octave") { const n = number(v, -OCTAVES, OCTAVES); return n === undefined ? n : Math.round(n) }
    if (k === "mono") return typeof v === "boolean" ? v : undefined
    return number(v, 0, 1)
}
const SOUND = ["bright", "resonance", "attack", "release", "drive", "tune"]     // SoundKnobs.qml's
const SYNTH = Object.keys(Rows.DEFAULTS).concat(Rows.ROW_KEYS, ["octave", "mono"])
const FM = Object.keys(FmPresets.DEFAULTS)

function fail(text) { return { error: text } }

// The values of one change, checked and clamped by `read` (undefined: not one it knows): { values } or { error }.
// Those already so are left out, so a finger that turns nothing leaves no undo step
function checked(values, keys, read, now) {
    if (!values || typeof values !== "object" || Array.isArray(values)) return fail("No values")
    const out = {}
    for (const k in values) {
        if (keys.indexOf(k) < 0) return fail("No such control: " + String(k).slice(0, 40))
        const v = read(k, values[k])
        if (v === undefined) return fail("Not a value for " + k)
        if (v !== now[k]) out[k] = v
    }
    return { values: out }
}

// One change asked as { do, index, … } for RemoteControl.apply, or { error }. `index` is the track's place now, −1 the
// master's (Song.master)
function change(op, ctx) {
    if (!op || typeof op !== "object") return fail("Not a change")
    const p = ctx.project
    if (op.op === "button") {
        return TRANSPORT.concat(HISTORY).indexOf(op.name) >= 0 ? { do: "button", name: op.name } : fail("No such button")
    }
    const onMaster = op.track === MASTER
    const index = onMaster ? -1 : p.tracks.findIndex(t => t.id === op.track)
    if (!onMaster && index < 0) return fail("That track is gone")
    const t = onMaster ? null : p.tracks[index]
    if (op.op === "effect") return effect(op, index, onMaster ? p.effects || [] : t.effects || [])
    if (onMaster) return fail("Only effects are the master's")
    switch (op.op) {
    case "pick": return { do: "pick", index: index }
    // An audio track's input opened for a take, or closed (AudioTakes.arm): one track at a time, and not part of the song
    case "arm":
        if (t.kind !== "audio") return fail("Only an audio track is armed")
        return typeof op.on === "boolean" ? { do: "arm", track: t.id, on: op.on } : fail("Not on or off")
    case "mix": {
        const got = checked(op.values, Mix.LIST.map(d => d.k).concat(["mute", "solo"]), (k, v) => {
            const d = Mix.LIST.find(x => x.k === k)
            return d ? number(v, d.min, d.max) : typeof v === "boolean" ? v : undefined
        }, t)
        return got.error ? got : { do: "track", index: index, values: got.values }
    }
    case "synth": {
        if (t.kind !== "synth") return fail("That track has another kind of sound now")
        const now = t.synth || {}
        // null puts a row's knob back where its preset has it (SynthRows' double click)
        const got = checked(op.values, SYNTH, (k, v) => v === null && Rows.ROW_KEYS.indexOf(k) >= 0 ? null : control(k, v),
                            withNulls(now, op.values))
        if (got.error) return got
        // As the window's own knob: one turned to its preset's place is no longer kept (Rows.keep)
        const next = Object.assign({}, now, got.values)
        for (const k in got.values) {
            if (got.values[k] !== null) got.values[k] = Rows.keep(next, k, got.values[k])
            if (got.values[k] === null && now[k] === undefined) delete got.values[k]
        }
        return { do: "synth", index: index, values: got.values }
    }
    case "fm": {
        if (t.kind !== "fm") return fail("That track has another kind of sound now")
        const got = checked(op.values, FM, control, FmPresets.full(t.fm || {}))
        return got.error ? got : { do: "fm", index: index, values: got.values }
    }
    case "sound": {
        if (t.kind !== "sampled") return fail("That track has another kind of sound now")
        const got = checked(op.values, SOUND, (k, v) => number(v, 0, 1), t.sound || {})
        return got.error ? got : { do: "sound", index: index, values: got.values }
    }
    case "preset": return preset(op.name, t, index)
    case "kit":
        if (t.kind !== "drums") return fail("That track has another kind of sound now")
        if (!(ctx.kits || []).some(k => k.id === op.kit)) return fail("No such kit")
        return { do: "track", index: index, sounds: true, values: op.kit === t.kit ? {} : { kit: op.kit } }
    case "program":
        if (t.kind !== "sampled") return fail("That track has another kind of sound now")
        if (!Number.isInteger(op.program) || op.program < 0 || op.program >= (ctx.programs || []).length) return fail("No such instrument")
        return { do: "track", index: index, sounds: true, values: op.program === t.program ? {} : { program: op.program } }
    }
    return fail("No such change")
}

// A row's knob the song hasn't set is already where null puts it
function withNulls(now, values) {
    const o = Object.assign({}, now)
    for (const k in values || {}) if (values[k] === null && o[k] === undefined) o[k] = null
    return o
}

// A whole sound, as the window's own list sets it (SynthRows.qml, FmPanel.qml)
function preset(name, t, index) {
    if (t.kind === "synth") {
        const p = Presets.LIST.find(x => x.name === name)
        if (!p) return fail("No such preset")
        const values = Object.assign({}, p.synth)
        for (const k of Rows.ROW_KEYS) values[k] = null
        return { do: "synth", index: index, values: values }
    }
    if (t.kind === "fm") {
        const p = FmPresets.LIST.find(x => x.name === name)
        return p ? { do: "fm", index: index, values: FmPresets.full(p.fm) } : fail("No such preset")
    }
    return fail("That track's sound has no presets")
}

// An effect's knobs, preset, or on and off: the one at `index` of its chain, as long as it is still of that `type`
function effect(op, index, chain) {
    const fx = Number.isInteger(op.index) ? chain[op.index] : undefined
    if (!fx || fx.type !== op.type) return fail("That effect is gone")
    const d = Effects.byType(fx.type)
    if (!d) return fail("An effect this Studio doesn't know")
    let params = {}
    if (op.preset !== undefined) {
        const p = d.presets.find(x => x.name === op.preset)
        if (!p) return fail("No such preset")
        params = Object.assign({}, p.params)
    }
    if (op.values !== undefined) {
        const got = checked(op.values, d.knobs.map(k => k.k), (k, v) => number(v, 0, 1),
                            Object.assign({}, fx.params, params))
        if (got.error) return got
        Object.assign(params, got.values)
    }
    const out = { do: "effect", index: index, effect: op.index, values: params }
    if (op.on !== undefined) {
        if (typeof op.on !== "boolean") return fail("Not on or off")
        if (op.on !== (fx.on !== false)) out.on = op.on
    }
    return out
}

// Whether a change does anything: a value already so, or a track already picked, needs no undo step and no message
function acts(c, at) {
    if (c.do === "pick") return c.index !== at.picked
    if (c.do === "arm") return c.on !== (at.armed === c.track)
    return c.do === "button" || c.on !== undefined || Object.keys(c.values).length > 0
}
// Whether it is the song's (an undo step): a pick, an arm and the transport aren't
function edits(c) { return ["pick", "arm", "button"].indexOf(c.do) < 0 }

// The song as change c leaves it, for the next one's check alone (Song.qml makes the real change)
function after(p, c) {
    if (!edits(c)) return p
    const out = Object.assign({}, p, { tracks: p.tracks.slice() })
    const owner = c.index < 0 ? out : out.tracks[c.index] = Object.assign({}, p.tracks[c.index])
    if (c.do === "track") Object.assign(owner, c.values)
    else if (c.do === "effect") {
        owner.effects = owner.effects.slice()
        const fx = owner.effects[c.effect] = Object.assign({}, owner.effects[c.effect])
        fx.params = Object.assign({}, fx.params, c.values)
        if (c.on !== undefined) fx.on = c.on
    } else {
        const s = owner[c.do] = Object.assign({}, owner[c.do])
        for (const k in c.values) { if (c.values[k] === null) delete s[k]; else s[k] = c.values[k] }
    }
    return out
}

// A message's changes, all of them or none ({ error }, stale when they were made for a song since replaced): a message
// half done would leave the page and the song telling different things
function read(msg, ctx) {
    const ops = msg.ops === undefined ? [] : msg.ops
    if (!Array.isArray(ops) || ops.length > MOST) return fail("Not a list of changes")
    const bare = ops.every(o => o && o.op === "button" && TRANSPORT.indexOf(o.name) >= 0)
    if (!ctx.project) return ops.length ? fail("No song is open") : { changes: [] }
    // Play and Stop mean the same whatever the song; anything else is for the one it was made for
    if (!bare && msg.era !== ctx.era) return { error: "The song changed meanwhile", stale: true }
    if (ops.length > 1 && ops.some(o => o && o.op === "button" && HISTORY.indexOf(o.name) >= 0)) return fail("Undo goes alone")
    const changes = []
    // Each is checked against the song as those before it leave it: a knob set back after a preset is a change
    let at = ctx
    for (const op of ops) {
        const c = change(op, at)
        if (c.error) return c
        if (!acts(c, at)) continue
        changes.push(c)
        at = Object.assign({}, at, c.do === "pick" ? { picked: c.index } : c.do === "arm" ? { armed: c.on ? c.track : -1 }
                                    : { project: after(at.project, c) })
    }
    return { changes: changes }
}
