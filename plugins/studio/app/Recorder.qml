import QtQuick
import "fm_presets.js" as FmPresets
import "effects.js" as Effects
import "synthrows.js" as SynthRows
import "mix.js" as Mix
import "pieces.js" as Pieces
import "knobwords.js" as KnobWords
import "wavesteps.js" as Steps

// What a MIDI keyboard does beyond playing (the engine plays its keys by itself, straight to the sound): while
// recording, its notes are written into the track they played, snapped to the grid; its knobs turn the picked synth's
// controls, an FM synth's (in the same places: Bell where Wave is, Tone where Dark–Bright is), or a sampled track's
// first six (SoundKnobs.qml). With the track's Effects page shown they turn the picked effect's knobs instead (#5321),
// its three to five left to right as the page shows them (knobs 6–8 nothing), and Shift + Track ◀ ▶ picks the effect
// before or after: only that effect's knobs are on screen, so the hardware turns what is seen, in the same places, rather
// than spreading the chain over the eight where a knob's effect would have to be guessed. The engine says which of the
// eight knobs a control change is (an Akai MPK Mini's CC 70–77, or 1–8 on an mk2, where another keyboard's mod wheel is
// CC 1: #5286), in the order the panel shows. A control surface's buttons (a Launchkey MK3's in its DAW mode, #5288) pick the track before or after,
// and its transport goes to the window as transport(): play (Play and Stop as Space), stop, record (⇧ Rec), punch (Rec
// alone: recording on or off as the song plays on, #5428), restart, click (the metronome).
// On the Mixer page knobs 1–2 turn the picked track's Volume and Pan (#5423), knobs 3–8 nothing: track n's volume on
// knob n (#5322) was hard to use, as a knob's track had to be counted, and the picked track is the one being worked on.
// With a piece of a drum track's kit picked there (#5431, Song.piece) they turn that piece's Volume and Pan instead.
// With a Launchkey's Capture MIDI held (#5368) knobs 1–4 turn the picked track's Volume, Pan, Reverb and Delay on any
// page, as a quick mix without going to the Mixer; mixTurned says what they set, as it may not be on screen.
// The knobs pick up (#5297): a keyboard's knobs are absolute pots, and one whose position isn't the sound's value takes
// over only once it reaches that value, so touching it doesn't make the value jump; until then `ghosts` says where it is.
// A Komplete Kontrol A's knobs (#5416) are endless and say how far they turned (`turn`): they move the value from
// where it is, so they need no pick-up; its Shift is the mix button, and `display` is what its screen shows. They also
// feel a finger (#5424): `touched` names the controls the touched knobs turn now, by the same keys as `ghosts`, so the
// one a hand is on is ringed on screen before it turns.
QtObject {
    id: rec
    required property QtObject song
    required property QtObject engine
    property bool on: false
    property real grid: 0.25
    property var held: ({})                 // key → { beat, vel, track } of notes down while recording
    // The notes held now while recording, drawn in the roll as they are played (#5379): [{ track, key, t, from, vel }],
    // t the grid's start the note will have, from the beat it went down on; its end is the playhead until it is let go
    property var live: []
    function showLive() {
        const out = []
        for (const id in held) {
            const h = held[id]
            out.push({ track: h.track, key: h.key, t: Math.round(h.beat / grid) * grid, from: h.beat, vel: h.vel })
        }
        live = out
    }
    // Every key down now, recording or not: "ch:key" → the track it plays. While one is down on the picked track, a
    // sound's change plays no preview note (#5375, Studio.hearChange): the held note already lets you hear it.
    property var down: ({})
    function sounding(track) {
        for (const id in down) if (down[id] === track) return true
        return false
    }
    // A synth's: the picked tile's knobs (#5364, SynthRows.qml), in reading order as the keyboard's 1–8; a Launchkey's
    // ▲ ▼ pick the tile before or after, and rowShown says so
    property int synthRow: 0
    readonly property var knobs: SynthRows.rowKeys(synthRow)
    signal rowShown(string name, int n, int of)
    onSynthRowChanged: { ghosts = {}; stepAcc = {} }
    function stepRow(d) {
        const n = SynthRows.ROWS.length
        synthRow = (synthRow + d + n) % n
        rowShown(SynthRows.ROWS[synthRow].name, synthRow + 1, n)
    }
    // A drum track's: ▲ ▼ pick the kit before or after (808, 909…, #5374), as its list on the Sound page does, and
    // kitShown says which, so the window can name it and play it
    signal kitShown(string name, int n, int of)
    function stepKit(d) {
        const kits = engine.kits || [], n = kits.length
        if (!n || !song.track) return
        let i = kits.findIndex(k => k.id === song.track.kit)
        // A kit this engine lacks: ▼ takes the first, ▲ the last
        i = i < 0 ? (d > 0 ? 0 : n - 1) : (i + d + n) % n
        song.setTrack(song.picked, { kit: kits[i].id })
        kitShown(kits[i].name, i + 1, n)
    }
    // A sampled track's: the seventh and eighth knob turn nothing there
    readonly property var soundKnobs: ["bright", "resonance", "attack", "release", "drive", "tune"]
    // An FM synth's in the same places: its five on screen (Bell, Length, Width, Motion, Bite), its pad's two ways
    // (Soft–Metallic, Struck–Swell), then Glide
    readonly property var fmKnobs: ["bell", "length", "width", "motion", "bite", "tone", "shape", "glide"]

    // The track's Effects page shown, and which of its effects is picked there (EffectsPanel.qml)
    property bool effectsShown: false
    property int effect: -1
    // The Mixer page shown: knobs 1–2 turn the picked track's Volume and Pan (#5423)
    property bool mixerShown: false
    // The Master's page shown (#5382): the knobs turn the master's picked effect, `effect` its place there
    property bool masterShown: false
    // The master's chain as a track's for the knobs: Song's track `master`, id −1 (no track has it)
    function masterTrack() { return { id: -1, effects: song.project && song.project.effects ? song.project.effects : [] } }

    signal transport(string button)
    // ▶ by the pads: the bottom panel's next page (#5374, +1); a Komplete Kontrol A's Shift + ◀M S▶ the one before or
    // after (#5426)
    signal stepPage(int d)
    // Shift + Track ◀ ▶ on the Effects page: the effect before (−1) or after (+1)
    signal stepEffect(int d)
    // Capture MIDI + a knob turned the picked track's mix control k (mix.js) to raw, or (caught false) not yet: the knob
    // takes it once turned to its value
    signal mixTurned(var track, string k, real raw, bool caught)

    // Recording's count-in (#5378): while counting, a note is recorded only if the grid snaps it onto `from` or later,
    // so one played a moment early lands on the start and the count's others are left out
    property bool counting: false
    property real from: -1
    function start(at) {
        from = typeof at === "number" ? at : -1
        held = {}
        lastLoop = loopOf(song.project)
        lastBeat = engine.beat
        on = true
        showLive()
    }
    function stop() {
        on = false
        held = {}
        showLive()
        closeStep()
    }

    // ---- Undo steps while recording (#5429): a take was one gesture from Rec to Stop, so with Rec left on, one undo
    // took back every pass played since, even across a loop moved between them. Now a pass is a step of its own: it
    // opens with its first note written (no note, no step) and closes when the loop, the marker or the picked track
    // changes, when the playhead comes round to the start again, and on undo or redo. Notes of the same pass stay one
    // step. A change made while a step is open (the loop moved) joins it, as it did the take.
    property bool stepOpen: false
    property string lastLoop: ""
    property real lastBeat: 0
    property real marker: 0
    function loopOf(p) { return p ? p.loopStart + ":" + p.loopEnd : "" }
    function openStep() {
        // A drag's gesture that ended meanwhile closed this one too: a new step for what comes next
        if (stepOpen && song.gesture) return
        song.beginGesture()
        stepOpen = true
    }
    function closeStep() {
        if (!stepOpen) return
        stepOpen = false
        song.endGesture()
    }
    onMarkerChanged: closeStep()
    property Connections stepWatch: Connections {
        target: rec.song
        function onPickedChanged() { rec.closeStep() }
        function onEraChanged() { rec.closeStep() }
        function onProjectChanged() {
            const l = rec.loopOf(rec.song.project)
            if (l !== rec.lastLoop) { rec.lastLoop = l; rec.closeStep() }
        }
    }
    property Connections passWatch: Connections {
        target: rec.engine
        ignoreUnknownSignals: true
        // The loop came round (or the playhead was put back): a new pass
        function onBeatChanged() {
            const b = rec.engine.beat
            if (rec.engine.playing && b < rec.lastBeat - 1e-3) rec.closeStep()
            rec.lastBeat = b
        }
    }

    function trackIndex(id) {
        const ts = song.project ? song.project.tracks : []
        for (let i = 0; i < ts.length; i++) if (ts[i].id === id) return i
        return -1
    }

    function midi(m) {
        if (m.type === "cc") { knob(m.knob, m.value, m.ch + ":" + m.cc); return }
        if (m.type === "mix") { knob(m.knob, m.value, m.ch + ":" + m.cc, true); return }
        if (m.type === "turn") { turn(m.knob, m.delta, m.mix); return }
        if (m.type === "touch") { touch(m.knob, m.on, m.mix); return }
        if (m.type === "button") { button(m.button); return }
        // The pitch wheel is played by the engine and not recorded (#5372)
        if (m.type === "bend") return
        if (m.type === "on" || m.type === "off") {
            const d = down
            if (m.type === "on") d[m.ch + ":" + m.key] = m.track
            else delete d[m.ch + ":" + m.key]
            down = d
        }
        if (!on || !engine.playing || m.track === null || m.track === undefined) return
        const id = m.ch + ":" + m.key
        if (m.type === "on") {
            if (counting && Math.round(m.beat / grid) * grid < from - 1e-6) return
            // A drum track keeps the note on its row's key (#5379): a pad's 43 sounds as Low tom and lands on its 45;
            // a key with no row's sound isn't recorded, as no row could show it
            const ti = trackIndex(m.track)
            const drums = ti >= 0 && song.project.tracks[ti].kind === "drums"
            const key = drums ? Pieces.rowKey(m.key, engine.drumKeys) : m.key
            if (key < 0) return
            const h = held
            h[id] = { beat: m.beat, vel: m.vel, track: m.track, key: key }
            held = h
            showLive()
            return
        }
        const h = held[id]
        if (!h) return
        delete held[id]
        showLive()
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
        openStep()
        song.setNotes(i, notes)
    }

    function button(name) {
        if (name === "prevTrack") song.pick(song.picked - 1)
        else if (name === "nextTrack") song.pick(song.picked + 1)
        // On the Sound page, where no effect is picked, Shift + Track steps the tracks as Track alone does
        else if (name === "prevEffect") effectsShown || masterShown ? stepEffect(-1) : song.pick(song.picked - 1)
        else if (name === "nextEffect") effectsShown || masterShown ? stepEffect(1) : song.pick(song.picked + 1)
        // ▲ ▼ by the pads: the synth's row above or below, or a drum track's kit, where its Sound page is shown
        else if ((name === "rowUp" || name === "rowDown") && song.track && song.track.kind === "synth" && !effectsShown && !mixerShown && !masterShown)
            stepRow(name === "rowUp" ? -1 : 1)
        else if ((name === "rowUp" || name === "rowDown") && song.track && song.track.kind === "drums" && !effectsShown && !mixerShown && !masterShown)
            stepKit(name === "rowUp" ? -1 : 1)
        else if (name === "nextPage") stepPage(1)
        else if (name === "prevPage") stepPage(-1)
        // Stop/Solo/Mute (Capture MIDI held: solo), the picked track's as m and s are
        else if (name === "mute" && song.track) song.setTrack(song.picked, { mute: !song.track.mute })
        else if (name === "solo" && song.track) song.setTrack(song.picked, { solo: !song.track.solo })
        // Quantise (Capture MIDI held: humanize, #5371), as q and ⇧Q: the window does them, through transport
        else if (["play", "stop", "record", "punch", "restart", "click", "quantize", "humanize", "undo", "redo"].indexOf(name) >= 0) transport(name)
    }

    // ---- Knobs

    property Timer knobIdle: Timer { interval: 700; onTriggered: rec.song.endGesture() }

    // A knob turned sends a message a step, a few hundred a second on a quick turn, and each change takes the whole song
    // through the window (copied, every view bound to it updated) and to the engine: the window fell behind, and the
    // knobs on screen lagged and jumped after the hand (#5295). So the first message of a turn is taken at once, and the
    // rest at most once a knobEvery, each knob at its latest value.
    readonly property int knobEvery: 30
    property var pending: null              // { id, era, kind, changes } not yet applied: the track by its id, kind
                                            // its own or an effect's, "fx:<index>:<type>"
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
        function onPickedChanged() { rec.ghosts = {}; rec.stepAcc = {} }
        function onPieceChanged() { rec.ghosts = {} }
        function onEraChanged() { rec.ghosts = {} }
    }
    // The sound's knobs and an effect's are on different pages: the markers of one aren't left on the other
    // nor an effect's on another's (another picked, or the picked one removed or replaced by a chain in its place)
    readonly property var shownChain: masterShown ? masterTrack().effects : effectsShown && song.track && song.track.effects ? song.track.effects : []
    readonly property string shownEffect: (effectsShown || masterShown) && effect >= 0 && shownChain[effect]
                                          ? (masterShown ? "master:" : "") + effect + ":" + shownChain[effect].type : ""
    // A Komplete Kontrol A's display (#5416): the picked track, and what the knobs turn now (a synth's row, the picked
    // effect, the Mixer's volumes); the engine draws them, 21 letters a line
    readonly property var display: {
        const t = song.track
        const fx = shownEffect ? shownChain[effect] : null
        const d = fx ? Effects.byType(fx.type) : null
        const pc = piecePicked() ? " › " + Pieces.name(song.piece, engine.drumRows) : ""
        const top = pageShown ? "Page: " + pageShown : masterShown ? "Master" : t ? (song.picked + 1) + " " + (t.name || t.kind) + pc : "No track"
        let what = "Sound"
        if (mixerShown) what = pc ? "Piece: 1 Volume 2 Pan" : "Mixer: 1 Volume 2 Pan"
        else if (effectsShown || masterShown)
            what = fx ? "FX " + (effect + 1) + "/" + shownChain.length + " " + (d ? d.name : fx.type) : "No effects"
        else if (t && t.kind === "synth") what = "Sound: " + SynthRows.ROWS[synthRow].name
        return [top, what].concat(knobLines)
    }
    // The knob touched or just turned (#5417): its name and value, and a bar of where it stands, on the bottom two
    // lines; none with nothing to turn on the page. `turnTick` reads a turn still waiting for the throttle
    readonly property var knobLines: {
        void turnTick
        if (!knobShown) return []
        const tg = target(song.track, knobShown.n, knobShown.mix)
        if (!tg) return []
        const t = tg.track || song.track
        const v = valueOf(t, tg.kind, tg.k)
        if (typeof v !== "number") return []
        // A synth's words from what waits for the throttle too (a Wave turned just before Shift)
        const tw = tg.kind === "synth" ? Object.assign({}, t, { synth: withPending(t, tg.kind) }) : t
        const w = KnobWords.words(tg, tw, v, synthRow)
        return [KnobWords.line(knobShown.n, w.label, w.value), KnobWords.bar(v)]
    }
    // { n, mix }: the last knob touched or turned, kept while a finger is on it and a moment after the last turn
    property var knobShown: null
    property int turnTick: 0
    property Timer knobShownIdle: Timer {
        interval: 1500
        onTriggered: {
            const on = Object.keys(rec.touching)
            rec.knobShown = on.length ? { n: parseInt(on[on.length - 1]), mix: rec.touching[on[on.length - 1]] } : null
        }
    }
    function showKnob(n, mix) {
        knobShown = { n: n, mix: !!mix }
        if (touching[n] === undefined) knobShownIdle.restart(); else knobShownIdle.stop()
    }
    // The page Shift + ◀ ▶ turned to, named a moment on the display's top line (#5426): the keyboard's own screen is
    // where the hand's eyes are
    property string pageShown: ""
    property Timer pageIdle: Timer { interval: 1500; onTriggered: rec.pageShown = "" }
    function showPageName(name) { pageShown = name; pageIdle.restart() }
    onEffectsShownChanged: ghosts = {}
    onMixerShownChanged: ghosts = {}
    onMasterShownChanged: ghosts = {}
    onShownEffectChanged: ghosts = {}

    // ---- Touch (#5424): the knobs a finger is on, each with its mix button held then ({ 0: false }). `touched` is
    // worked out from what they turn now, so another page, track, tile or effect moves the ring with them, and a knob
    // with nothing to turn there rings nothing.
    property var touching: ({})
    function touch(n, on, mix) {
        if (n === null || n === undefined || n < 0 || n > 7) return
        const o = Object.assign({}, touching)
        if (on) o[n] = !!mix; else delete o[n]
        touching = o
        // Its name stays a moment after the finger lifts, as after a turn
        if (on) showKnob(n, mix)
        else if (knobShown && knobShown.n === n) knobShownIdle.restart()
    }
    // An engine started again never says the knobs it had touched were let go
    property Connections engineWatch: Connections {
        target: rec.engine
        ignoreUnknownSignals: true
        function onStarted() { rec.touching = {}; rec.knobShown = null }
    }
    readonly property var touched: {
        const out = {}
        for (const n in touching) {
            const tg = target(song.track, parseInt(n), touching[n])
            if (tg) out[markKey(tg.kind, tg.k, tg.track)] = true
        }
        return out
    }

    function controlName(t, n) {
        if (t.kind === "sampled") return n < soundKnobs.length ? soundKnobs[n] : null
        if (t.kind === "fm") return fmKnobs[n]
        if (t.kind === "synth") return n < knobs.length ? knobs[n] : null
        return null
    }
    // What knob n turns now on the picked track t, as { kind, k }, or null: on the Effects page the picked effect's
    // knob n (its kind naming the effect's place and type, so one moved or replaced meanwhile isn't turned for it)
    // `mix` (Capture MIDI held) or the Mixer page (#5423): knobs 1–2 the picked track's mix (mix.js's order: Volume, Pan)
    // On the Master's page (#5382) the master's picked effect's, as a track's (`track` the master's, masterTrack())
    function target(t, n, mix) {
        if (!mix && mixerShown && piecePicked())
            return n < Pieces.LIST.length ? { kind: "piece:" + song.piece, k: Pieces.LIST[n].k, track: t } : null
        if (mix || mixerShown) return t && n < Mix.LIST.length ? { kind: "mix", k: Mix.LIST[n].k, track: t } : null
        if (masterShown) t = masterTrack()
        if (!t) return null
        if (effectsShown || masterShown) {
            const fx = t.effects && effect >= 0 ? t.effects[effect] : null
            const d = fx ? Effects.byType(fx.type) : null
            return d && n < d.knobs.length ? { kind: "fx:" + effect + ":" + fx.type, k: d.knobs[n].k, track: t } : null
        }
        const k = controlName(t, n)
        return k ? { kind: t.kind, k: k } : null
    }
    // A drum track's kit piece picked on the Mixer page (#5431)
    function piecePicked() { return song.piece >= 0 && song.track !== null && song.track.kind === "drums" && song.track.piecesOpen === true }
    // The key a control's marker (ghost, touch ring) goes by on screen: a mix knob's its track's column's (every track
    // has a "volume"), a piece's its column's, the rest the control's own name
    function markKey(kind, k, t) {
        if (kind === "mix") return "mix:" + k + ":" + t.id
        if (kind.indexOf("piece:") === 0) return "piece:" + k + ":" + t.id + ":" + kind.split(":")[1]
        return k
    }
    // A piece's control as a knob's 0–1, and back (pieces.js's ranges; Pan's middle steps its centre, as mixRaw's)
    function pieceDef(k) { return Pieces.LIST.find(d => d.k === k) }
    function piecePos(t, key, k) {
        const d = pieceDef(k)
        return (Pieces.get(t, key)[k] - d.min) / (d.max - d.min)
    }
    function pieceRaw(k, v) {
        const d = pieceDef(k), raw = d.min + v * (d.max - d.min)
        return Math.abs(raw - d.reset) < (d.max - d.min) / 127 ? d.reset : raw
    }

    // The track's synth with the changes still waiting for the throttle over it
    function withPending(t, kind) {
        const s = Object.assign({}, t.synth || {})
        if (pending && pending.era === song.era && pending.id === t.id && pending.kind === kind) Object.assign(s, pending.changes)
        return s
    }
    // An endless knob steps Wave or Shift once turned this far (a share of the range) one way: a small turn's delta
    // would round back to the step it is on (#5377)
    readonly property real stepTurn: 0.06
    property var stepAcc: ({})
    // The value the control has now: a change waiting for the throttle first, as it is the newest
    function valueOf(t, kind, k) {
        if (kind === "mix") {
            const w = pending && pending.era === song.era && pending.kind === "mix" ? pending.changes[t.id + ":" + k] : undefined
            return w !== undefined ? w : mixPos(t, k)
        }
        // The synth's Wave and Shift (#5377) stand on steps: their place is the step's, read from the song with what waits
        if (kind === "synth" && Steps.stepped(k)) return Steps.pos(withPending(t, kind), k)
        if (pending && pending.era === song.era && pending.id === t.id && pending.kind === kind && pending.changes[k] !== undefined)
            return pending.changes[k]
        if (kind.indexOf("piece:") === 0) return piecePos(t, parseInt(kind.split(":")[1]), k)
        if (kind.indexOf("fx:") === 0) {
            const fx = t.effects[effect], d = Effects.byType(fx.type)
            return fx.params[k] !== undefined ? fx.params[k] : d.presets[0].params[k]
        }
        if (t.kind === "sampled") {
            const s = t.sound && t.sound[k] !== undefined ? t.sound : song.soundDefaults()
            return s[k]
        }
        if (t.kind === "fm") return FmPresets.full(t.fm || {})[k]
        // A row knob a song hasn't set stands where the macros put it
        return t.synth ? SynthRows.value(t.synth, k) : undefined
    }
    // A track's mix control as a knob's 0–1, and back (mix.js's ranges: pan is −1–1, volume goes past 1)
    function mixDef(k) { return Mix.LIST.find(d => d.k === k) }
    function mixPos(t, k) {
        const d = mixDef(k), raw = t[k] !== undefined ? t[k] : d.reset
        return (raw - d.min) / (d.max - d.min)
    }
    // A knob's 128 steps have no middle one: on Pan, 63 and 64 would be L1 and R1, so both are the centre
    function mixRaw(k, v) {
        const d = mixDef(k), raw = d.min + v * (d.max - d.min)
        return d.centred && Math.abs(raw) < (d.max - d.min) / 127 ? 0 : raw
    }
    function catches(key, t, kind, k, v, prev) {
        if (!pickup) return true
        const cur = valueOf(t, kind, k)
        if (cur === undefined || cur === null) return true
        // Wave and Shift (#5377): a knob anywhere in the step they stand on has caught them
        if (kind === "synth" && Steps.stepped(k) && Steps.fromPos(k, v) === Steps.fromPos(k, cur)) return true
        const o = owner[key]
        if (o && o.id === t.id && o.kind === kind && o.k === k && Math.abs(o.v - cur) < 1e-6) return true
        if (Math.abs(v - cur) <= catchWidth) return true
        return prev !== undefined && (prev - cur) * (v - cur) <= 0
    }
    function setGhost(k, v) {
        const g = Object.assign({}, ghosts)
        if (v === null) { if (g[k] === undefined) return; delete g[k] } else g[k] = v
        ghosts = g
    }

    // An endless knob turned by delta (a share of the range): what it turns now moved from its value, clamped to 0–1.
    // It is always caught, as it starts from the value rather than from a position of its own.
    function turn(n, delta, mix) {
        if (n === null || n === undefined || n < 0 || n > 7 || !delta) return
        if (pending && pending.era !== song.era) pending = null
        const tg = target(song.track, n, mix)
        if (!tg) return
        const cur = valueOf(tg.track || song.track, tg.kind, tg.k)
        let v = Math.max(0, Math.min(1, (typeof cur === "number" ? cur : 0) + delta))
        if (tg.kind === "synth" && Steps.stepped(tg.k)) {
            // Its turns add up until they make a step; another control turned starts again
            const a = stepAcc[n] && stepAcc[n].k === tg.k ? stepAcc[n].sum + delta : delta
            if (Math.abs(a) < stepTurn - 1e-9) { stepAcc[n] = { k: tg.k, sum: a }; showKnob(n, mix); turnTick++; return }
            stepAcc[n] = { k: tg.k, sum: 0 }
            v = Math.max(0, Math.min(1, cur + (a > 0 ? 1 : -1) / (Steps.count(tg.k) - 1)))
        }
        knob(n, v * 127, "turn:" + n, mix, true)
        showKnob(n, mix)
        turnTick++
    }

    function knob(n, value, physical, mix, endless) {
        if (n === null || n === undefined || n < 0 || n > 7) return
        const v = value / 127
        // Where the knob is, whatever it turns: a turn on a drum track still moves it, and must uncatch it
        const key = physical || String(n)
        const prev = phys[key]
        phys[key] = v
        // A turn waiting from before the song was replaced (undo, open) is dropped, and doesn't count as the value
        if (pending && pending.era !== song.era) pending = null
        const tg = target(song.track, n, mix)
        const t = tg && tg.track ? tg.track : song.track
        const k = tg ? tg.k : null
        const kind = tg ? tg.kind : ""
        const ghostKey = k ? markKey(kind, k, t) : k
        const caught = k && (endless || catches(key, t, kind, k, v, prev))
        // A knob that moved without setting its control has left the value it set
        if (!caught) delete owner[key]
        if (!k) return
        if (mix) mixTurned(t, k, caught ? mixRaw(k, v) : mixRaw(k, valueOf(t, kind, k)), !!caught)
        if (!caught) {
            setGhost(ghostKey, v)
            ghostIdle.restart()
            return
        }
        // What the control is set to, which the owner must match: Pan's middle steps are its centre
        const piece = kind.indexOf("piece:") === 0
        const stepped = kind === "synth" && Steps.stepped(k)
        const set = kind === "mix" ? mixPos({ [k]: mixRaw(k, v) }, k)
                  : piece ? (pieceRaw(k, v) - pieceDef(k).min) / (pieceDef(k).max - pieceDef(k).min)
                  : stepped ? Steps.fromPos(k, v) / (Steps.count(k) - 1) : v
        owner[key] = { id: t.id, kind: kind, k: k, v: set }
        setGhost(ghostKey, null)
        // One undo step for a turn, however many messages it sends; while recording a pass's step is open, it joins that
        if (!stepOpen || !song.gesture) { song.beginGesture(); knobIdle.restart() }
        // Another track picked meanwhile (Track ◀ ▶): what was waiting goes to the track it was turned on
        // Mix controls wait together by track id and control, so Volume and Pan turned at once still go through the
        // throttle, and a turn on a track picked before still goes to that track
        if (pending && (pending.kind !== kind || (kind !== "mix" && pending.id !== t.id))) flushKnobs()
        if (!pending) pending = { id: t.id, era: song.era, kind: kind, changes: {} }
        // A step of Wave or Shift may set both (a new wave keeps the shift's target); the rest their own value
        if (stepped) Object.assign(pending.changes, Steps.set(withPending(t, kind), k, Steps.fromPos(k, v)))
        else pending.changes[kind === "mix" ? t.id + ":" + k : k] = set
        if (!knobThrottle.running) { flushKnobs(); knobThrottle.start() }
    }

    // What the knobs turned since the last change, as one change of the track (or its effect) they were turned on: the
    // track found by its id, as a track moved or removed meanwhile changes the indexes; dropped when the song was
    // replaced (another opened, undo)
    function flushKnobs() {
        const p = pending
        pending = null
        if (!p || !song.project || p.era !== song.era) return
        if (p.kind === "mix") {
            // Each track's controls together, one change a track
            const by = {}
            for (const key in p.changes) {
                const [id, k] = key.split(":")
                by[id] = by[id] || {}
                by[id][k] = mixRaw(k, p.changes[key])
            }
            for (const id in by) {
                const j = trackIndex(parseInt(id))
                if (j >= 0) song.setTrack(j, by[id])
            }
            return
        }
        // The master's (#5382): Song's track `master`
        // A track's turn whose track is gone meanwhile is dropped: trackIndex's −1 is also the master's index (review)
        const i = p.id === -1 ? song.master : trackIndex(p.id)
        if (p.id !== -1 && i < 0) return
        const t = i === song.master ? masterTrack() : song.project.tracks[i]
        if (p.kind.indexOf("piece:") === 0) {
            // A piece's Volume and Pan, on a track that is still a drum track (#5431)
            if (t.kind !== "drums") return
            const raw = {}
            for (const k in p.changes) raw[k] = pieceRaw(k, p.changes[k])
            song.setPiece(i, parseInt(p.kind.split(":")[1]), raw)
            return
        }
        if (p.kind.indexOf("fx:") === 0) {
            const j = parseInt(p.kind.split(":")[1]), type = p.kind.split(":")[2]
            // The track's own chain, which it was turned on, even if a note effect's tab opened meanwhile (#5367)
            if (t.effects && t.effects[j] && t.effects[j].type === type) song.setEffectParams(i, j, p.changes, true)
            return
        }
        if (t.kind !== p.kind) return
        if (p.kind === "sampled") song.setSound(i, p.changes)
        else if (p.kind === "fm") song.setFm(i, p.changes)
        else song.setSynth(i, p.changes)
    }
}
