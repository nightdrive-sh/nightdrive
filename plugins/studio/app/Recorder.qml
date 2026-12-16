import QtQuick
import "fm_presets.js" as FmPresets

// What a MIDI keyboard does beyond playing (the engine plays its keys by itself, straight to the sound): while
// recording, its notes are written into the track they played, snapped to the grid; its knobs turn the picked synth's
// controls, an FM synth's (in the same places: Bell where Wave is, Tone where Dark–Bright is), or a sampled track's
// first six (SoundKnobs.qml). The engine says which of the eight knobs a control change
// is (an Akai MPK Mini's CC 70–77, or 1–8 on an mk2, where another keyboard's mod wheel is CC 1: #5286), in the order
// the panel shows. A control surface's buttons (a Launchkey MK3's in its DAW mode, #5288) pick the track before or after,
// and its transport goes to the window as transport(): play (Play and Stop as Space), stop, record, restart, click (the metronome).
// The knobs pick up (#5297): a keyboard's knobs are absolute pots, and one whose position isn't the sound's value takes
// over only once it reaches that value, so touching it doesn't make the value jump; until then `ghosts` says where it is.
QtObject {
    id: rec
    required property QtObject song
    required property QtObject engine
    property bool on: false
    property real grid: 0.25
    property var held: ({})                 // key → { beat, vel, track } of notes down while recording
    // A synth's: the five knobs on screen left to right, then the pad's two ways (Dark–Bright, Pluck–Pad) and Sub, so the
    // keyboard's first knobs are the ones the panel shows as knobs (#5288), as an instrument track's six are
    readonly property var knobs: ["wave", "length", "width", "motion", "bite", "bright", "shape", "sub"]
    // A sampled track's: the seventh and eighth knob turn nothing there
    readonly property var soundKnobs: ["bright", "resonance", "attack", "release", "drive", "tune"]
    // An FM synth's in the same places: its five on screen (Bell, Length, Width, Motion, Bite), its pad's two ways
    // (Soft–Metallic, Struck–Swell), then Glide
    readonly property var fmKnobs: ["bell", "length", "width", "motion", "bite", "tone", "shape", "glide"]

    signal transport(string button)

    function start() {
        held = {}
        song.beginGesture()
        on = true
    }
    function stop() {
        on = false
        held = {}
        song.endGesture()
    }

    function trackIndex(id) {
        const ts = song.project ? song.project.tracks : []
        for (let i = 0; i < ts.length; i++) if (ts[i].id === id) return i
        return -1
    }

    function midi(m) {
        if (m.type === "cc") { knob(m.knob, m.value, m.ch + ":" + m.cc); return }
        if (m.type === "button") { button(m.button); return }
        if (!on || !engine.playing || m.track === null || m.track === undefined) return
        const id = m.ch + ":" + m.key
        if (m.type === "on") {
            const h = held
            h[id] = { beat: m.beat, vel: m.vel, track: m.track, key: m.key }
            held = h
            return
        }
        const h = held[id]
        if (!h) return
        delete held[id]
        const i = trackIndex(h.track)
        if (i < 0) return
        const p = song.project
        const [ls, le] = p.loopEnd > p.loopStart ? [p.loopStart, p.loopEnd] : [0, song.beats]
        let end = m.beat
        if (end < h.beat) end += le - ls          // let go after the loop came round
        const t = Math.round(h.beat / grid) * grid
        const len = Math.max(grid, Math.round((end - h.beat) / grid) * grid)
        if (t >= le) return
        const notes = p.tracks[i].notes.filter(n => !(n.key === h.key && Math.abs(n.t - t) < 1e-6))
        notes.push({ t: t, len: Math.min(len, le - t), key: h.key, vel: h.vel })
        song.setNotes(i, notes)
    }

    function button(name) {
        if (name === "prevTrack") song.pick(song.picked - 1)
        else if (name === "nextTrack") song.pick(song.picked + 1)
        else if (["play", "stop", "record", "restart", "click"].indexOf(name) >= 0) transport(name)
    }

    // ---- Knobs

    property Timer knobIdle: Timer { interval: 700; onTriggered: rec.song.endGesture() }

    // A knob turned sends a message a step, a few hundred a second on a quick turn, and each change takes the whole song
    // through the window (copied, every view bound to it updated) and to the engine: the window fell behind, and the
    // knobs on screen lagged and jumped after the hand (#5295). So the first message of a turn is taken at once, and the
    // rest at most once a knobEvery, each knob at its latest value.
    readonly property int knobEvery: 30
    property var pending: null              // { id, era, kind, changes } not yet applied: the track by its id
    property Timer knobThrottle: Timer {
        interval: rec.knobEvery
        onTriggered: if (rec.pending) { rec.flushKnobs(); restart() }
    }

    // ---- Pick-up (soft takeover, #5297): a knob is caught on a control while the value there is the one it last set;
    // otherwise (another track or control since, the panel's mouse, a preset, undo) it turns nothing until its position
    // reaches the value: within catchWidth of it, or passing it between two messages. Then it follows again.
    property bool pickup: true
    readonly property real catchWidth: 2 / 127
    // By the physical knob (channel:CC), not its place n: an MPK's and a Launchkey's first knobs both turn n = 0, and
    // one's position must not count as the other's having passed the value
    property var phys: ({})                 // each knob's last position (0–1), as its messages said
    property var owner: ({})                // each knob's { id, kind, k, v }: the control it caught, and the value it set
    // Where the picked track's uncaught knobs are, by control ({ bright: 0.2 }), for a faint marker on screen; cleared
    // a while after the last such turn, on a catch, and when another track is picked or the song replaced
    property var ghosts: ({})
    readonly property int ghostFor: 2500
    property Timer ghostIdle: Timer { interval: rec.ghostFor; onTriggered: rec.ghosts = {} }
    property Connections songWatch: Connections {
        target: rec.song
        function onPickedChanged() { rec.ghosts = {} }
        function onEraChanged() { rec.ghosts = {} }
    }

    function controlName(t, n) {
        if (t.kind === "sampled") return n < soundKnobs.length ? soundKnobs[n] : null
        if (t.kind === "fm") return fmKnobs[n]
        if (t.kind === "synth") return knobs[n]
        return null
    }
    // The value the control has now: a change waiting for the throttle first, as it is the newest
    function valueOf(t, k) {
        if (pending && pending.era === song.era && pending.id === t.id && pending.kind === t.kind && pending.changes[k] !== undefined)
            return pending.changes[k]
        if (t.kind === "sampled") {
            const s = t.sound && t.sound[k] !== undefined ? t.sound : song.soundDefaults()
            return s[k]
        }
        if (t.kind === "fm") return FmPresets.full(t.fm || {})[k]
        return t.synth ? t.synth[k] : undefined
    }
    function catches(key, t, k, v, prev) {
        if (!pickup) return true
        const cur = valueOf(t, k)
        if (cur === undefined || cur === null) return true
        const o = owner[key]
        if (o && o.id === t.id && o.kind === t.kind && o.k === k && Math.abs(o.v - cur) < 1e-6) return true
        if (Math.abs(v - cur) <= catchWidth) return true
        return prev !== undefined && (prev - cur) * (v - cur) <= 0
    }
    function setGhost(k, v) {
        const g = Object.assign({}, ghosts)
        if (v === null) { if (g[k] === undefined) return; delete g[k] } else g[k] = v
        ghosts = g
    }

    function knob(n, value, physical) {
        if (n === null || n === undefined || n < 0 || n > 7) return
        const v = value / 127
        // Where the knob is, whatever it turns: a turn on a drum track still moves it, and must uncatch it
        const key = physical || String(n)
        const prev = phys[key]
        phys[key] = v
        // A turn waiting from before the song was replaced (undo, open) is dropped, and doesn't count as the value
        if (pending && pending.era !== song.era) pending = null
        const t = song.track
        const k = t ? controlName(t, n) : null
        const caught = k && catches(key, t, k, v, prev)
        // A knob that moved without setting its control has left the value it set
        if (!caught) delete owner[key]
        if (!k) return
        if (!caught) {
            setGhost(k, v)
            ghostIdle.restart()
            return
        }
        owner[key] = { id: t.id, kind: t.kind, k: k, v: v }
        setGhost(k, null)
        // One undo step for a turn, however many messages it sends
        if (!rec.on) { song.beginGesture(); knobIdle.restart() }
        // Another track picked meanwhile (Track ◀ ▶): what was waiting goes to the track it was turned on
        if (pending && (pending.id !== t.id || pending.kind !== t.kind)) flushKnobs()
        if (!pending) pending = { id: t.id, era: song.era, kind: t.kind, changes: {} }
        pending.changes[k] = v
        if (!knobThrottle.running) { flushKnobs(); knobThrottle.start() }
    }

    // What the knobs turned since the last change, as one change of the track they were turned on: found by its id, as
    // a track moved or removed meanwhile changes the indexes; dropped when the song was replaced (another opened, undo)
    function flushKnobs() {
        const p = pending
        pending = null
        if (!p || !song.project || p.era !== song.era) return
        const i = trackIndex(p.id)
        if (i < 0 || song.project.tracks[i].kind !== p.kind) return
        if (p.kind === "sampled") song.setSound(i, p.changes)
        else if (p.kind === "fm") song.setFm(i, p.changes)
        else song.setSynth(i, p.changes)
    }
}
