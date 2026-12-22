import QtQuick
import "fm_presets.js" as FmPresets
import "effects.js" as Effects
import "clips.js" as Clips
import "regions.js" as Regions
import "notefx.js" as NoteFx
import "pieces.js" as Pieces

// The song being made: its data (the project as the engine reads it, engine/docs/protocol.md), which track is picked, undo and
// redo, and every change to it. A change goes to the engine at once (the whole song, or one track while a control is
// dragged) and to the disk a moment later. Nothing else in the window changes the project: it calls these functions.
QtObject {
    id: song
    required property QtObject engine
    property string folder: ""
    property string path: ""
    property var project: null
    property int picked: 0
    // The picked track's note-effect group (#5367) whose chain the effect functions below edit, its tab open; 0: the
    // track's own effects
    property int noteFx: 0
    // The picked track's kit piece picked on the Mixer page (#5431), its key: a MIDI keyboard's knobs 1 and 2 turn its
    // Volume and Pan there. −1 for none; another track picked (or the same one by its own column) lets it go.
    property int piece: -1
    property int rev: 0                       // bumped on every change, for views that draw from the project
    property int era: 0                       // bumped when the song is replaced whole (open, undo, redo): a change
                                              // made for the one before must not land on it (Recorder's knobs)
    property int opens: 0                     // bumped when another song is opened (not by a rename): a take recorded
                                              // in one must not land in the next (AudioTakes)
    readonly property var track: project && project.tracks.length ? project.tracks[Math.min(picked, project.tracks.length - 1)] : null
    readonly property real beats: project ? project.bars * project.beatsPerBar : 32
    readonly property int undoDepth: 200
    readonly property int saveDelay: 800

    // The song as it was opened (#5310), for Revert: songs are saved as you go, so this is the way back to it. Kept in
    // memory only, as it was on open (a new song: as made); a rename keeps it, under the new name
    property string opened: ""
    // A function, not a binding: the song is written out to compare, which only the open settings need on each change
    function differsFromOpened() { return project !== null && opened !== "" && JSON.stringify(project) !== opened }

    property var undoStack: []
    property var redoStack: []
    property bool gesture: false              // a drag is under way: its changes make one undo step
    // Whose drags are open: the window's own ("desk") and the iPad's ("remote", #5726), each ended by its own, so a finger
    // lifted there doesn't end a drag of the mouse here
    property var holding: ({})
    // The song was replaced under an open drag (undo): the drag's own step went with it, so what follows makes another
    property bool reopen: false

    function clone(o) { return JSON.parse(JSON.stringify(o)) }

    // A copy of the song to change track i's own keys in: the song and its track list new, that track a copy of its
    // keys, every other track and the track's own lists (notes, synth, effects) shared with the song as it is. Safe as
    // nothing changes a song in place: each edit makes a copy (undo keeps them as JSON). A whole clone of a big song on
    // every step of a knob took ~5 ms of the window's time, more than a frame at 120 Hz (#5317).
    function withTrack(i) {
        const p = Object.assign({}, project)
        p.tracks = project.tracks.slice()
        p.tracks[i] = Object.assign({}, project.tracks[i])
        return p
    }

    function pushUndo() {
        if (!project) return
        undoStack.push(JSON.stringify(project))
        if (undoStack.length > undoDepth) undoStack.shift()
        redoStack = []
    }

    // Each track's notes as last sent to the engine, by its id: while they are still those, a track goes without them
    // (and without its linked copies' lists, which the engine never reads), so a knob's step on a track of 128 notes is a
    // few hundred bytes rather than 5.8 kB (#5324). A list is never changed in place (withTrack), so the same list is the
    // same notes; a song sent whole (here, or by Studio to a restarted engine) gives the engine every track's.
    property var sentNotes: ({})
    function sendTrack(t) {
        if (sentNotes[t.id] === t.notes) {
            const light = Object.assign({}, t)
            delete light.notes; delete light.patterns; delete light.regions
            engine.send({ cmd: "track", track: light })
        } else {
            sentNotes[t.id] = t.notes
            engine.send({ cmd: "track", track: t })
        }
    }
    function sendProject() {
        const sent = {}
        for (const t of project.tracks) sent[t.id] = t.notes
        sentNotes = sent
        engine.send({ cmd: "project", project: project })
    }

    // The song changed: tell the engine (onlyTrack: just that track, which is cheap while a control is dragged; the
    // master's effects alone for `master`)
    function changed(onlyTrack) {
        rev++
        if (onlyTrack === master) engine.send({ cmd: "master", effects: project.effects || [] })
        else if (onlyTrack !== undefined && onlyTrack !== null) sendTrack(project.tracks[onlyTrack])
        else sendProject()
        saveTimer.restart()
    }

    function apply(p, onlyTrack) {
        if (!gesture || reopen) pushUndo()
        reopen = false
        project = p
        changed(onlyTrack)
    }

    function beginGesture(who) {
        holding[who || "desk"] = true
        if (!gesture) { pushUndo(); gesture = true; reopen = false }
    }
    function endGesture(who) {
        delete holding[who || "desk"]
        gesture = Object.keys(holding).length > 0
    }

    function undo() {
        if (!undoStack.length) return
        redoStack.push(JSON.stringify(project))
        project = JSON.parse(undoStack.pop())
        era++
        picked = Math.min(picked, project.tracks.length - 1)
        changed()
    }
    function redo() {
        if (!redoStack.length) return
        undoStack.push(JSON.stringify(project))
        project = JSON.parse(redoStack.pop())
        era++
        picked = Math.min(picked, project.tracks.length - 1)
        changed()
    }

    // ---- The song as a whole

    function open(p, file) {
        // A drum note on a key no row has (a pad's 43, recorded before #5379) moves to the row it sounds as (Low tom's
        // 45), where it can be seen and deleted; the file has it there from the next save. Its linked copies' phrases
        // too, before they are matched to the notes, so the copies stay linked
        for (const t of p && p.tracks ? p.tracks : []) {
            if (t.kind !== "drums") continue
            if (t.notes) t.notes = Pieces.rowNotes(t.notes, engine.drumKeys)
            for (const pat of t.patterns || []) if (pat.notes) pat.notes = Pieces.rowNotes(pat.notes, engine.drumKeys)
        }
        // Linked copies' notes told whose they are (#5323): the engine saves them without it
        if (p && p.tracks) p.tracks = p.tracks.map(t => Regions.tag(t))
        // The shared reverb and delay, and each track's sends to them, are gone (#5382): a song from before loses the
        // keys, which nothing reads, so they don't ride along in it for ever (nor make Revert think it changed)
        if (p) {
            delete p.reverb; delete p.delay
            for (const t of p.tracks || []) { delete t.reverb; delete t.delay }
        }
        project = p
        era++
        opens++
        path = file
        picked = 0
        undoStack = []
        redoStack = []
        opened = JSON.stringify(p)
        rev++
        sendProject()
    }

    // Back to the song as it was opened: one undo step, so ⌘Z takes it back, and saved as any change. The name stays the
    // one it has now (renamed() keeps the copy's in step), as the file is that name's
    function revert() {
        if (!differsFromOpened()) return
        pushUndo()
        project = JSON.parse(opened)
        era++
        picked = Math.min(picked, project.tracks.length - 1)
        changed()
    }

    function setSong(changes) {
        const p = clone(project)
        // A new tempo: an audio track's clips keep their bars, and the pieces of a take cut in two (#5318) still meet,
        // as their lengths are in seconds (clips.js retime)
        if (changes.tempo !== undefined && changes.tempo !== p.tempo)
            for (const t of p.tracks) if (t.clips && t.clips.length) t.clips = Clips.retime(t.clips, p.tempo, changes.tempo)
        for (const k in changes) p[k] = changes[k]
        apply(p)
    }

    function save() {
        if (project && path) engine.send({ cmd: "save", path: path, project: project })
    }

    property Timer saveTimer: Timer { interval: song.saveDelay; onTriggered: song.save() }

    // An edit still waiting for its timer, saved now: before another song takes this one's place, and before quitting
    function flush() {
        if (!saveTimer.running) return
        saveTimer.stop()
        save()
    }

    // Renamed in the load menu or the song's settings (SongFiles.qml): the file and the name inside are the new ones, and no undo step brings
    // the old name back (undo would export it under the old one), so the steps kept take the new name too
    function renamed(file, name) {
        const rename = s => { const o = JSON.parse(s); o.name = name; return JSON.stringify(o) }
        undoStack = undoStack.map(rename)
        redoStack = redoStack.map(rename)
        if (opened) opened = rename(opened)
        const p = clone(project)
        p.name = name
        project = p
        path = file
        rev++
        save()
    }

    // ---- Tracks

    function nextId() {
        let id = 1
        for (const t of project.tracks) id = Math.max(id, t.id + 1)
        return id
    }

    function newTrack(kind, name) {
        return {
            id: 0, name: name, kind: kind, kit: "808", program: 0,
            synth: { wave: 0.67, bright: 0.55, shape: 0.3, length: 0.5, width: 0.3, motion: 0, bite: 0.3,
                     sub: 0, resonance: 0.2, glide: 0, octave: 0, mono: false },
            sound: soundDefaults(),
            fm: FmPresets.full({}),
            volume: 0.8, pan: 0, mute: false, solo: false, notes: []
        }
    }

    // A new song's tracks and settings (Studio's ⌘N, which gives it its frame): drums, bass, keys (the SoundFont's piano
    // when there is one) and a lead, 8 bars at 110
    function blank(name, sampled) {
        const keys = sampled ? Object.assign(newTrack("sampled", "Keys"), { program: 0 }) : newTrack("synth", "Keys")
        const tracks = [
            newTrack("drums", "Drums"),
            Object.assign(newTrack("synth", "Bass"), {
                synth: { wave: 0.67, bright: 0.3, shape: 0.35, length: 0.35, width: 0.1, motion: 0, bite: 0.55,
                         sub: 0.5, resonance: 0.2, glide: 0.2, octave: -1, mono: true } }),
            keys,
            // Its echoes and room its own effects, as the sends to the shared ones were (#5382)
            Object.assign(newTrack("synth", "Lead"), { effects: [Effects.make("delay"), Effects.make("reverb")] })
        ]
        tracks.forEach((t, i) => t.id = i + 1)
        return { version: 1, name: name, tempo: 110, bars: 8, beatsPerBar: 4, loopStart: 0, loopEnd: 0,
                 scale: { root: 9, mode: "minor" }, tracks: tracks }
    }

    function addTrack(kind) {
        const p = clone(project)
        const names = { synth: "Synth", drums: "Drums", sampled: "Instrument", fm: "FM", audio: "Audio" }
        const t = newTrack(kind, names[kind])
        // Recorded sound (#5318): its input (the system's default source, mono from its first channel) and its clips
        if (kind === "audio") { t.input = { node: "", stereo: false, channel: 1 }; t.clips = [] }
        t.id = nextId()
        p.tracks.push(t)
        apply(p)
        picked = p.tracks.length - 1
    }

    function removeTrack(i) {
        if (project.tracks.length <= 1) return
        const p = clone(project)
        p.tracks.splice(i, 1)
        apply(p)
        // A track deleted from its menu need not be the picked one (#5422): the picked track stays picked
        picked = Math.min(i < picked ? picked - 1 : picked, p.tracks.length - 1)
    }

    function duplicateTrack(i) {
        const p = clone(project)
        const t = clone(p.tracks[i])
        t.id = nextId()
        t.name = t.name + " 2"
        p.tracks.splice(i + 1, 0, t)
        apply(p)
        // The picked track's copy (⌘D) is picked; another's, from its menu, leaves the pick on the same track (#5422)
        picked = i === picked ? i + 1 : i < picked ? picked + 1 : picked
    }

    function moveTrack(i, d) {
        const j = i + d
        if (j < 0 || j >= project.tracks.length) return
        const p = clone(project)
        const t = p.tracks.splice(i, 1)[0]
        p.tracks.splice(j, 0, t)
        apply(p)
        // The pick follows its track: the moved one, or the one it swapped places with (#5422)
        picked = picked === i ? j : picked === j ? i : picked
    }

    // Changes to one track's own keys (volume, kit, name…). A change of kind, kit or program builds a new instrument,
    // which needs the whole song sent; anything else goes as the track alone.
    function setTrack(i, changes) {
        const p = withTrack(i)
        let whole = false
        for (const k in changes) {
            if (k === "kind" || k === "solo") whole = true
            p.tracks[i][k] = changes[k]
        }
        apply(p, whole ? null : i)
    }

    function setSynth(i, changes) {
        const p = withTrack(i)
        const s = Object.assign({}, p.tracks[i].synth)
        // null takes a key away: a row knob back where the macros put it (a preset picked, #5364)
        for (const k in changes) { if (changes[k] === null) delete s[k]; else s[k] = changes[k] }
        p.tracks[i].synth = s
        apply(p, i)
    }

    // A sampled track's knobs (SoundKnobs.qml), each at the engine's default: the instrument as recorded
    function soundDefaults() { return { bright: 1, resonance: 0, attack: 0, release: 0, drive: 0, tune: 0.5 } }

    function setSound(i, changes) {
        const p = withTrack(i)
        // A track saved before the knobs has none: it gets them all at their defaults
        const s = Object.assign(soundDefaults(), p.tracks[i].sound || {})
        for (const k in changes) s[k] = changes[k]
        p.tracks[i].sound = s
        apply(p, i)
    }

    // An FM track's controls (FmPanel.qml); one without them yet (a synth track turned FM) starts from the defaults
    function setFm(i, changes) {
        const p = withTrack(i)
        const s = FmPresets.full(p.tracks[i].fm || {})
        for (const k in changes) s[k] = changes[k]
        p.tracks[i].fm = s
        apply(p, i)
    }

    // A drum track's kit piece's Volume (dB) and Pan (#5431, pieces.js): the track alone sent, as a mix knob's step
    function setPiece(i, key, changes) {
        const p = withTrack(i)
        p.tracks[i].pieces = Pieces.set(p.tracks[i].pieces, key, changes)
        if (!p.tracks[i].pieces.length) delete p.tracks[i].pieces
        apply(p, i)
    }
    function pickPiece(i, key) { pick(i); piece = key }
    // Its pieces' columns shown or folded away (the track's `piecesOpen`, saved with the song): folded with its picked
    // piece, the track is what the knobs turn again
    function setPiecesOpen(i, on) {
        const t = project ? project.tracks[i] : null
        if (!t || !!t.piecesOpen === on) return
        setTrack(i, { piecesOpen: on })
        if (!on && i === picked) piece = -1
    }

    // ---- A track's own effects (#5299; effects.js): each change one undo step (a knob's turn one gesture), the track
    // alone sent to the engine, which builds a new chain only when the effects' kinds or order changed. A track left
    // with none loses the key, so a song whose effects were all taken away is again as it was without them (Revert).
    // With a note-effect group's tab open (noteFx), its chain is the one they edit, as the track's would be; `own`
    // names the track's chain whatever is open (a MIDI knob's change, throttled from the Effects page: Recorder)
    // Track MASTER is the master's chain (#5382), the song's own `effects`, over the whole mix: the same functions
    // edit it, and it alone goes to the engine ({cmd: "master"}).
    readonly property int master: -1
    function groupOf(i, own) { return !own && noteFx && i === picked && project.tracks[i] && NoteFx.byId(project.tracks[i], noteFx) ? noteFx : 0 }
    function effectsOf(i, own) {
        if (i === master) return project.effects || []
        const t = project.tracks[i], g = groupOf(i, own)
        return !t ? [] : g ? NoteFx.byId(t, g).effects : t.effects || []
    }
    function editEffects(i, fn, own) {
        // The effects are changed in place: a copy of their own
        const list = clone(effectsOf(i, own))
        const result = fn(list)
        if (i === master) {
            const p = Object.assign({}, project)
            if (list.length) p.effects = list
            else delete p.effects
            apply(p, master)
            return result
        }
        const p = withTrack(i)
        const t = p.tracks[i], g = groupOf(i, own)
        if (g) p.tracks[i] = NoteFx.setEffects(t, g, list)
        else if (list.length) t.effects = list
        else delete t.effects
        apply(p, i)
        return result
    }
    // Added at the chain's end, at its first preset (or the one named): its index
    function addEffect(i, type, preset) {
        const fx = Effects.make(type, preset)
        if (!fx) return -1
        return editEffects(i, list => { list.push(fx); return list.length - 1 })
    }
    function removeEffect(i, j) { editEffects(i, list => list.splice(j, 1)) }
    // A copy right after it, on or off and its knobs as they are (the effect list's menu, #5363): the copy's index
    function duplicateEffect(i, j) {
        return editEffects(i, list => {
            if (!list[j]) return j
            list.splice(j + 1, 0, clone(list[j]))
            return j + 1
        })
    }
    // Its knobs back at its first preset, as a knob's double click sets one; on or off stays. A newer Studio's kind,
    // which this one doesn't know the defaults of, is left as it is.
    function resetEffect(i, j) {
        const fx = effectsOf(i)[j]
        if (!fx || !Effects.byType(fx.type)) return
        editEffects(i, list => { list[j].params = Effects.make(list[j].type).params })
    }
    // To index k of the chain (dragged there in EffectChain.qml, #5349), the others closing up: its new index. One
    // that stays where it is changes nothing, so it leaves no undo step.
    function moveEffect(i, j, k) {
        const n = effectsOf(i).length
        if (j < 0 || j >= n) return j
        k = Math.max(0, Math.min(n - 1, k))
        if (k === j) return j
        return editEffects(i, list => { list.splice(k, 0, list.splice(j, 1)[0]); return k })
    }
    function setEffectOn(i, j, on) { editEffects(i, list => { if (list[j]) list[j].on = on }) }
    function setEffectParam(i, j, k, v) { const o = {}; o[k] = v; setEffectParams(i, j, o) }
    // Several knobs at once, as a MIDI keyboard's turns come (Recorder.qml)
    function setEffectParams(i, j, changes, own) { editEffects(i, list => { if (list[j]) Object.assign(list[j].params, changes) }, own) }
    function setEffectPreset(i, j, name) {
        editEffects(i, list => {
            const fx = list[j] && Effects.make(list[j].type, name)
            if (fx) list[j].params = fx.params
        })
    }
    // A chain preset (Effects.CHAINS) in place of the track's effects
    function setChain(i, name) {
        const c = Effects.CHAINS.find(x => x.name === name)
        if (!c) return
        editEffects(i, list => {
            list.length = 0
            for (const e of c.effects) list.push(Effects.make(e.type, e.preset))
        })
    }

    // An audio track's clips (#5318; clips.js makes the list): one undo step, the track alone sent to the engine
    function setClips(i, clips) {
        const p = withTrack(i)
        p.tracks[i].clips = clips
        apply(p, i)
    }

    // The notes as an edit left them; with linked copies (#5323, regions.js) what changed in one is changed in all. join:
    // a new note inside a copy is the copy's (the pencil), else the track's own (a recording)
    // carry: the groups of the notes' own effects a paste brought along (#5367, notefx.js settle)
    function setNotes(i, notes, join, carry) {
        const p = withTrack(i)
        p.tracks[i] = NoteFx.settle(Regions.fold(p.tracks[i], notes, join === true), carry)
        apply(p, i)
    }
    // The track's notes, patterns and regions at once: a linked paste, Unlink, a region deleted (regions.js)
    function setLinked(i, t, carry) {
        const p = withTrack(i)
        p.tracks[i].notes = t.notes
        if (t.regions) { p.tracks[i].patterns = t.patterns; p.tracks[i].regions = t.regions }
        else { delete p.tracks[i].patterns; delete p.tracks[i].regions }
        p.tracks[i] = NoteFx.settle(p.tracks[i], carry)
        apply(p, i)
    }

    // ---- Effects on some of a track's notes (#5367, notefx.js): one undo step each, the track sent to the engine. Folded
    // into its linked copies (regions.js) as any change of the notes, so every copy of a note has its effect.
    // The notes at idx (indices into its notes) given an effect of their own, `type` at its first preset (or the one
    // named; none: an empty chain): the new group's id, 0 when nothing was done
    function addNoteFx(i, idx, type, preset) {
        const t = project && project.tracks[i]
        if (!t || !idx.length) return 0
        const fx = type ? Effects.make(type, preset) : null
        const r = NoteFx.make(t, idx, fx ? [fx] : [])
        refold(i, r.track)
        return r.id
    }
    // Group id's effect taken off its notes
    function removeNoteFx(i, id) {
        const t = project && project.tracks[i]
        if (t && NoteFx.byId(t, id)) refold(i, NoteFx.remove(t, id))
    }
    // Track i as `t`, whose notes changed: through its linked copies, from the notes it had
    function refold(i, t) {
        const p = withTrack(i)
        p.tracks[i] = NoteFx.settle(Regions.fold(Object.assign({}, t, { notes: project.tracks[i].notes }), t.notes, false))
        apply(p, i)
    }

    // The song as a section's change left it (#5329, sections.js makes it): a marker renamed, stretched, added or
    // deleted, or what is in a section moved or copied on every track. One undo step, the whole song sent. null (no
    // change) leaves no step.
    function arrange(p) { if (p) apply(p) }

    function pick(i) { if (project) picked = Math.max(0, Math.min(project.tracks.length - 1, i)) }

    // ---- The tracks drawn faint behind the picked one's notes (the roll, an audio lane): not the muted, nor those
    // hidden from it (h, #5348). `skip` is a kind left out: the roll leaves out the drums, a lane the audio tracks.
    // Hidden is the song's, saved and undone as any change; the track still plays, and is drawn as ever when picked.
    function background(skip) {
        if (!project) return []
        return project.tracks.filter((t, i) => i !== picked && t.kind !== skip && !t.mute && !t.hidden)
    }
    function toggleHidden(i) {
        const t = project ? project.tracks[i] : null
        if (t) setTrack(i, { hidden: !t.hidden })
    }

    // ---- The first track of a kind, for MIDI pads (drums) and the like
    function firstOfKind(kind) {
        if (!project) return null
        for (const t of project.tracks) if (t.kind === kind) return t
        return null
    }

    // ---- Which track a MIDI keyboard plays (the picked one) and which its pads play (the first drum track)
    // Read from `picked` and `project`, never `track`: `track`'s binding first runs while the project is still null, so
    // it only starts listening to `picked` after this handler does, and here it would still be the track picked before
    // (#5283: the keyboard played the previous pick). Worked out again on every change, as a track added or removed moves
    // both, but sent only when it differs from the last sent (#5376): a knob's every step changes the project, and sent
    // the same target again, half the messages a turn sent the engine. `force`: a restarted engine, which has none.
    property string midiTargetSent: ""
    function sendMidiTarget(force) {
        const ts = project ? project.tracks : []
        const t = ts.length ? ts[Math.min(picked, ts.length - 1)] : null
        const drums = firstOfKind("drums")
        const msg = { cmd: "midiTarget", track: t ? t.id : null, drums: drums ? drums.id : null }
        const key = msg.track + ":" + msg.drums
        if (!force && key === midiTargetSent) return
        midiTargetSent = key
        engine.send(msg)
    }
    onPickedChanged: { piece = -1; sendMidiTarget() }
    // A song replaced whole (open, undo, redo, revert) keeps no piece picked: the index may be the same, but not the
    // piece the user picked (review)
    onEraChanged: { piece = -1; reopen = gesture }
    onProjectChanged: sendMidiTarget()
}
