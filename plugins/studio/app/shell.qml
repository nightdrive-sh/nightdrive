import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit
import "clips.js" as Clips

// Studio, Nightdrive's music app: notes drawn with a pencil on tracks, played by Studio's own synth and FM synth, drum
// machines and a SoundFont's instruments (README.md). This file is only the window and its engine; Studio.qml is what's in it.
ShellRoot {
    FloatingWindow {
        id: win
        title: "Studio"
        implicitWidth: 1280
        implicitHeight: 820
        color: studio.look.bg
        onClosed: studio.close()

        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        Engine { id: engine }
        FramePerf { id: perf; engine: engine }

        Studio {
            id: studio
            anchors.fill: parent
            engine: engine
            // No / at its end: the open song's path is compared with the list's as a string (SongFiles)
            folder: (Quickshell.env("STUDIO_SONGS") || (Quickshell.env("HOME") + "/Music/Studio")).replace(/(.)\/+$/, "$1")
        }

        IpcHandler {
            target: "studio"
            function play(): void { studio.play() }
            function stop(): void { studio.stop() }
            function restart(): void { studio.restart() }
            // For checks: where the song plays, or the marker when it doesn't
            function position(): string { return JSON.stringify({ playing: studio.engine.playing, beat: studio.engine.beat, marker: studio.marker }) }
            function newSong(): void { studio.newSong() }
            function songs(): void { studio.openSongs() }
            function openSettings(): void { studio.showSettings = true }
            // For pictures of the panels (#5316): the scale's, and every panel closed again
            function openScale(): void { studio.showScale = true }
            function revert(): void { studio.revert() }
            function rename(name: string): void { const f = win.findNamed(studio, "songName"); if (f) { f.text = name; f.editingFinished() } }
            function closePanels(): void { studio.showSettings = false; studio.showScale = false; studio.showSongs = false }
            // For checks and screenshots: the song as the window holds it
            function song(): string { return JSON.stringify(studio.project) }
            function trackMenu(i: int): void { studio.trackMenu(i) }
            // The i-th song's menu in the open songs (#5301), as its right click gives it: false with no such row
            function songMenu(i: int): bool { return studio.songMenu(i) }
            // For checks and pictures of the selection (#5278), as a test window gets keys but no mouse: a box from
            // (beat, key) to (beat, key), left drawn when done is false; a drag of a selected note; what is selected
            // The roll's tool (#5381): "draw" or "select", as d and v
            function tool(t: string): void { studio.setTool(t) }
            function selectBox(t0: real, key0: int, t1: real, key1: int, done: bool): void { studio.pianoRoll.tests.testBox(t0, key0, t1, key1, done) }
            function dragNote(t: real, key: int, t1: real, key1: int): bool { return studio.pianoRoll.tests.testDrag(t, key, t1, key1) }
            // An Alt click's chord at (beat, key), for checks and pictures (#5325): false when nothing was drawn
            function chord(t: real, key: int): bool { return studio.pianoRoll.tests.testChord(t, key) }
            // A Shift drag's repeated note on key's row from beat t0 to t1, let go when done (#5326): false when it can't
            function repeat(t0: real, t1: real, key: int, done: bool): bool { return studio.pianoRoll.tests.testRepeat(t0, t1, key, done) }
            // The notes' own effects (#5367), for checks and pictures: f on the selected notes; the selected notes given
            // an effect of type at its first preset without the menu (its group's id, its tab opened); a group's tab
            // opened as its tile's click does; the open group and the roll's tiles
            function noteEffect(): void { studio.noteEffect() }
            function addNoteFx(type: string): int {
                const id = studio.songModel.addNoteFx(studio.songModel.picked, studio.pianoRoll.sel, type, "")
                if (id) studio.openNoteFx(id)
                return id
            }
            function openNoteFx(id: int): void { studio.openNoteFx(id) }
            function noteFx(): string {
                const tiles = []
                win.findAll(studio.pianoRoll, o => (o.objectName || "").indexOf("noteFxTile:") === 0, tiles)
                return JSON.stringify({ page: studio.panelPage, group: studio.songModel.noteFx,
                                        tiles: tiles.filter(o => o.visible).length, selected: studio.pianoRoll.sel })
            }
            // The wheel turned n notches over the note at (beat, key), ⇧ held or not (#5366); hold leaves its tip shown
            function wheelNote(t: real, key: int, n: int, shift: bool, hold: bool): bool { return studio.pianoRoll.velocity.test(t, key, n, shift, hold) }
            function selected(): string { return JSON.stringify(studio.pianoRoll.sel) }
            // Linked copies (#5323): ⌘C, ⌘V (linked) and ⌘⌥V (plain) at the marker, u, and a region's menu
            function copyNotes(): void { studio.pianoRoll.copySelected() }
            function setMarker(beat: real): void { studio.marker = beat }
            function pasteAt(beat: real, linked: bool): void { studio.marker = beat; linked ? studio.pianoRoll.paste() : studio.pianoRoll.pastePlain() }
            function unlink(): bool { return studio.pianoRoll.unlinkSelected() }
            function regionMenu(n: int): bool { return studio.pianoRoll.regionMenu(n) }
            // The song's sections (#5329), as the strip's mouse does it: section i dragged to start at beat (copy: ⌥, a
            // copy put there), an edge ("left", "right") dragged to beat, left held when done is false; a click on one;
            // its menu (-1: the empty strip's at beat); L
            function sectionDrag(i: int, beat: real, copy: bool, done: bool): bool { return studio.sections.testDrag(i, beat, copy, done) }
            function sectionStretch(i: int, edge: string, beat: real, done: bool): bool { return studio.sections.testStretch(i, edge, beat, done) }
            function sectionPick(i: int): void { studio.sections.pick(i) }
            function sectionMenu(i: int, beat: real): bool { return studio.sections.testMenu(i, beat) }
            function sectionLoop(): void { studio.sections.loopAt(studio.marker) }
            // For checks and pictures of the zoom buttons (#5314): "in", "out" or "fit" (#5380) pressed as a click does (nothing at the
            // zoom's limit); the zoom, the grid's width and the view after
            function zoomButton(which: string): string {
                const b = win.findNamed(studio, "zoom:" + which)
                if (b) b.press()
                return JSON.stringify(studio.pianoRoll.zoomState())
            }
            function zoomState(): string { return JSON.stringify(studio.pianoRoll.zoomState()) }
            // For checks and pictures of the knobs (#5277): the visible knob named label turned as a vertical drag of dy
            // pixels (up is more; fine as with ⇧), through the knob's own drag; its value after, or -1 with none. On the
            // synth's page, where several tiles have a Rise or a Wobble, the picked tile's (#5364)
            function turnKnob(label: string, dy: real, fine: bool): real {
                const syn = win.findNamed(studio, "synthRows")
                const tile = syn ? win.findNamed(syn, "tile:" + syn.rowNow.name) : null
                const k = (tile && win.findNamed(tile, "knob:" + label)) || win.findNamed(studio, "knob:" + label)
                if (!k) return -1
                k.turn(dy, fine)
                return k.value
            }
            // A point on the synth's curve (#5370: "rise", "hold", "peak" …) dragged dx, dy pixels, through its own drag;
            // held there until done, for pictures. The track's synth after, or "" with no such point on show
            function dragPoint(id: string, dx: real, dy: real, done: bool): string {
                const hs = win.findNamed(studio, "curveHandles")
                const i = hs ? hs.points.findIndex(p => p.id === id) : -1
                if (i < 0 || !hs.spots[i]) return ""
                const s = hs.spots[i]
                hs.begin(i, s.x, s.y, false)
                hs.drag(s.x + dx, s.y + dy, false)
                if (done) hs.end()
                return JSON.stringify(studio.track.synth)
            }
            // For pictures of an instrument track's list (#5311): its families (true) or the family's instruments
            function showFamilies(on: bool): void { const d = win.findNamed(studio, "instrumentList"); if (d) d.families = on }
            // A MIDI keyboard's message as the engine sends it ({"type": "cc", "knob": 0, "value": 20}, {"type": "button",
            // "button": "nextTrack"}), for checks and pictures of the knobs' pick-up (#5297); what is shown of the knobs
            // that haven't caught their value yet
            function midi(message: string): string {
                studio.knobs.midi(JSON.parse(message))
                return JSON.stringify(studio.knobs.ghosts)
            }
            // The controls ringed for a Komplete Kontrol A's touched knobs (#5424; touched with midi's
            // {"type": "touch", "knob": 0, "on": true})
            function touched(): string { return JSON.stringify(studio.knobs.touched) }
            // The transport bar drawn as if playing at beat (or stopped), for pictures without a sound engine (#5308)
            function showPlaying(on: bool, beat: real): void {
                const t = win.findNamed(studio, "transport")
                if (t) { t.previewPlaying = on; t.previewBeat = beat }
            }
            // The transport bar drawn counting in to a recording, `left` beats to go (0: not), for pictures (#5378)
            function showCounting(left: int): void { const t = win.findNamed(studio, "transport"); if (t) t.previewCount = left }
            // Each of the transport's controls' x, to check that Play's other state moves nothing (#5308)
            function transportLayout(): string { const t = win.findNamed(studio, "transport"); return t ? JSON.stringify(t.layout()) : "{}" }
            // The transport's grid menu opened, for pictures of it (#5312)
            function gridMenu(): void { const t = win.findNamed(studio, "transport"); if (t) t.openGrid() }
            // The visible offer of better sounds clicked (#5290), for checks and pictures: false with none on show
            function getSounds(): bool { const o = win.findNamed(studio, "betterSounds"); if (o) o.start(); return o !== null }
            // A track's effects (#5299): the page, + Effect's menu, an effect added (its preset by name, "" its first) or a
            // chain, one picked, and an effect's preset list as the pictures want it
            function effectsPage(on: bool): void { studio.showPage(on ? "effects" : "sound") }
            // The bottom panel's Mixer page (#5322), or back to the page before
            function mixer(on: bool): void { if (on !== studio.mixerPage) studio.toggleMixer() }
            // The Master's page (#5382): the Effects page for the master's chain, or back to the Mixer
            function master(on: bool): void { studio.showPage(on ? "master" : "mixer") }
            // Scrolled to its end, the Master column in sight at a narrow width (pictures, #5339)
            function mixerEnd(): void { const p = win.findNamed(studio, "mixerPanel"); if (p) p.toEnd() }
            // For checks: each track's mix as the Mixer page shows it, and the meters' levels by track id; a drum
            // track's kit pieces open or not and those turned, and the piece picked (#5431)
            function mixerState(): string {
                return JSON.stringify({ page: studio.panelPage, levels: studio.engine.levels, piece: studio.songModel.piece,
                    master: (studio.project && studio.project.effects || []).map(f => ({ type: f.type, on: f.on })),
                    tracks: (studio.project ? studio.project.tracks : []).map(t => ({ id: t.id, name: t.name,
                        volume: t.volume, pan: t.pan, mute: t.mute, solo: t.solo, piecesOpen: !!t.piecesOpen,
                        pieces: t.pieces || [] })) })
            }
            // A drum track's kit pieces opened or folded away on the Mixer page, as its ▸ does (#5431)
            function pieces(i: int, on: bool): void { studio.songModel.setPiecesOpen(i, on) }
            // A kit piece picked on the Mixer page, as a click on its column does (#5431)
            function pickPiece(i: int, key: int): void { studio.songModel.pickPiece(i, key) }
            function effectMenu(chains: bool): void {
                const p = win.findNamed(studio, "effectsPanel"), a = win.findNamed(studio, "addEffect")
                if (!p || !a) return
                p.openMenu(a)
                if (chains) p.menuPicked({ id: "chains" })
            }
            // The list's right-click menu (#5363) as a right click there opens it: on effect j, or -1 its empty room
            function effectRowMenu(j: int): void { const p = win.findNamed(studio, "effectChain"); if (p) p.rightClick(j) }
            function addEffect(type: string, preset: string): int { const p = win.findNamed(studio, "effectsPanel"); if (!p) return -1; p.add(type, preset || undefined); return p.picked }
            function effectChain(name: string): void { const p = win.findNamed(studio, "effectsPanel"); if (p) p.chain(name) }
            function pickEffect(j: int): void { const p = win.findNamed(studio, "effectsPanel"); if (p) p.current = j }
            // The effect list held mid-drag for a picture (#5349): row `from` over gap `slot`; -1 lets go without a move
            function effectDrag(from: int, slot: int): void {
                const ch = win.findNamed(studio, "effectChain")
                if (ch) { ch.dragged = from; ch.slot = from < 0 ? -1 : slot }
            }
            // Frame times and the engine's messages over a span (FramePerf.qml, #5317)
            // The Hub's songs (HubSync.qml, #5328): the switch, and a run now rather than a minute after the last save
            function hubSync(): string { const h = win.findNamed(studio, "hubSync"); return h ? JSON.stringify({ on: h.on, hubSet: h.hubSet, pending: h.pending, last: h.last }) : "{}" }
            function hubSyncNow(): void { const h = win.findNamed(studio, "hubSync"); if (h) h.now() }
            function perfStart(): void { perf.start() }
            function perfStop(): string { return JSON.stringify(perf.stop()) }
            function perfEdits(n: int): string { return JSON.stringify(perf.edits(studio.songModel, n)) }
            // A knob turned by a hand for a span (#5376): how "mouse" (the knob labelled label on the picked tile, as
            // turnKnob finds it) or "midi" (a keyboard's knob 1), perSec steps a second, until perfTurnStop
            function perfTurn(how: string, label: string, perSec: int): bool {
                const syn = win.findNamed(studio, "synthRows")
                const tile = syn ? win.findNamed(syn, "tile:" + syn.rowNow.name) : null
                const k = (tile && win.findNamed(tile, "knob:" + label)) || win.findNamed(studio, "knob:" + label)
                if (how === "mouse" && !k) return false
                perf.turnStart(how, k, studio.knobs, perSec)
                return true
            }
            function perfTurnStop(): string { return JSON.stringify(perf.turnStop()) }
            // The engine's audio thread since the last ask (its `stats`, docs/protocol.md): asked, then read once come
            function engineStats(): string { const s = studio.engine.stats; studio.engine.send({ cmd: "stats" }); return JSON.stringify(s) }
            function synthRow(i: int): void { studio.knobs.synthRow = i }
            // Audio tracks (#5318), for checks and pictures: a track added and picked, the picked one armed or not,
            // a clip picked, cut at a beat, moved, deleted (each as the lane's mouse and keys do it), and the state
            function addTrack(kind: string): void { studio.songModel.addTrack(kind) }
            function pickTrack(i: int): void { studio.songModel.pick(i) }
            function arm(on: bool): void { if (on !== (studio.audioTakes.armed === (studio.project.tracks[studio.songModel.picked] || {}).id)) studio.toggleArm() }
            function record(): void { studio.record() }
            function pickClip(i: int): void { studio.audioLane.sel = i }
            function splitAt(beat: real): bool { return studio.audioLane.splitHere(beat) }
            function moveClip(i: int, beat: real): void {
                const l = studio.audioLane
                studio.songModel.setClips(studio.songModel.picked, Clips.move(l.clips, i, beat, studio.project.tempo))
            }
            function deleteClip(i: int): bool { studio.audioLane.sel = i; return studio.audioLane.deleteSelected() }
            // A clip's gain (#5319): a file of the songs' folder put down as a clip, a gain set as the handle sets it,
            // Normalize, and the clip's menu
            function addClip(file: string, start: real, offset: real, len: real): void {
                const l = studio.audioLane
                studio.songModel.setClips(studio.songModel.picked, Clips.place(l.clips, { file: file, start: start, offset: offset, len: len }, studio.project.tempo))
            }
            function clipGain(i: int, db: real): void { studio.audioLane.setGain(i, db) }
            function normalizeClip(i: int): void { studio.audioLane.normalize(i) }
            function clipMenu(i: int): void {
                const l = studio.audioLane, c = l.clips[i]
                if (c) l.openMenu(i)
            }
            function audio(): string {
                const t = studio.track, e = studio.engine
                return JSON.stringify({ armed: studio.audioTakes.armed, engineArmed: e.armed, recording: studio.audioTakes.recording,
                    inputs: e.inputs.length, peak: e.inputPeak, take: e.takeSecs, sel: studio.audioLane.sel,
                    clips: t && t.clips ? t.clips : [] })
            }
            // The bottom panel scrolled to x in a window too narrow for it, for pictures of its right side
            function scrollPanel(x: real): void { const p = win.findNamed(studio, "bottomPanel"); if (p) p.scrollTo(x) }
        }
        // Every item under item that pick says yes to, into out (the roll's tiles, #5367)
        function findAll(item, pick, out) {
            if (pick(item)) out.push(item)
            const kids = item.children || []
            for (let i = 0; i < kids.length; i++) findAll(kids[i], pick, out)
        }
        function findNamed(item, name) {
            if (item.objectName === name && item.visible) return item
            const kids = item.children || []
            for (let i = 0; i < kids.length; i++) {
                const k = findNamed(kids[i], name)
                if (k) return k
            }
            return null
        }
        // kit/app.sh's stop (`nightstudio quit`, restart) asks this first, before it kills the window
        IpcHandler { target: "leave"; function quit(): void { studioKeep.leave(); studio.leave() } }
    }
    // Where the window is, over a restart, a crash and a reload (#5906)
    StudioKeep { id: studioKeep; studio: studio }
    Connections { target: studio; function onClosedByUser() { studioKeep.close() } }
}
