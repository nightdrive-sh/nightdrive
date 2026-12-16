import QtQuick

// What a MIDI keyboard does beyond playing (the engine plays its keys by itself, straight to the sound): while
// recording, its notes are written into the track they played, snapped to the grid; its knobs turn the picked synth's
// controls, an FM synth's (in the same places: Bell where Wave is, Tone where Dark–Bright is), or a sampled track's
// first six (SoundKnobs.qml). The engine says which of the eight knobs a control change
// is (an Akai MPK Mini's CC 70–77, or 1–8 on an mk2, where another keyboard's mod wheel is CC 1: #5286), in the order
// the panel shows. A control surface's buttons (a Launchkey MK3's in its DAW mode, #5288) pick the track before or after,
// and its transport goes to the window as transport(): play (Play and Stop as Space), stop, record, restart.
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
        if (m.type === "cc") { knob(m.knob, m.value); return }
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
        else if (["play", "stop", "record", "restart"].indexOf(name) >= 0) transport(name)
    }

    // ---- Knobs

    property Timer knobIdle: Timer { interval: 700; onTriggered: rec.song.endGesture() }

    function knob(n, value) {
        const t = song.track
        if (n === null || n === undefined || n < 0 || n > 7 || !t) return
        const sampled = t.kind === "sampled"
        if (t.kind !== "synth" && t.kind !== "fm" && !(sampled && n < soundKnobs.length)) return
        // One undo step for a turn, however many messages it sends
        if (!rec.on) { song.beginGesture(); knobIdle.restart() }
        const o = {}
        o[(sampled ? soundKnobs : t.kind === "fm" ? fmKnobs : knobs)[n]] = value / 127
        if (sampled) song.setSound(song.picked, o)
        else if (t.kind === "fm") song.setFm(song.picked, o)
        else song.setSynth(song.picked, o)
    }
}
