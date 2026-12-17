import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "TrackColors.js" as TrackColors
import "playhead.js" as Playhead
import "sections.js" as Sections

// Studio's window, inside: the tracks on the left, the transport over the pencil's roll, and the picked track's sound
// (its synth, FM synth, kit or instrument, and its mix) below. It holds the song (Song.qml) and talks to the engine (Engine.qml,
// given by shell.qml); the parts it lays out only show and signal.
Item {
    id: studio
    required property QtObject engine
    required property string folder           // where songs are kept (~/Music/Studio)
    readonly property QtObject look: c
    readonly property Item pianoRoll: roll   // for shell.qml's checks over IPC
    readonly property QtObject knobs: recorder   // the same: a MIDI keyboard's knob turned without one
    readonly property QtObject songModel: song   // the same: FramePerf's measured edits (#5317)
    readonly property QtObject audioTakes: takes // the same: arming and the takes (#5318)
    readonly property Item audioLane: lane
    readonly property Item sections: sectionStrip   // the same: the song's sections (#5329)
    focus: true

    AppLook { id: c }
    KeyHelp { id: keyHelp }
    Song { id: song; engine: studio.engine; folder: studio.folder }
    // Studio's own settings, the same on every machine (docs/sync.md): the metronome is how one works, not part of a
    // song, so it is kept here rather than in the .studio file, where turning it on would be an edit to undo and save
    NdSettings { id: prefs; area: "studio" }
    // Each song exported for the Hub a minute after its edits, for Companion's Studio view (#5328)
    HubSync { id: hubSync; objectName: "hubSync"; folder: studio.folder; prefs: prefs }
    Recorder {
        id: recorder; song: song; engine: studio.engine; grid: studio.grid
        // On the Effects page the hardware's knobs turn the picked effect's, Shift + Track ◀ ▶ pick another (#5321)
        effectsShown: studio.effectsPage && studio.track !== null
        // On the Mixer page knob n turns track n's volume (#5322)
        mixerShown: studio.mixerPage
        effect: bottomPanel.effectsPanel.picked
        onStepEffect: d => bottomPanel.effectsPanel.step(d)
        // A Launchkey's buttons (#5288): Play as Space, Stop only stops (twice: silence), Shift+Play as Enter
        onTransport: button => {
            if (button === "play") studio.play()
            else if (button === "stop") studio.stop()
            else if (button === "record") studio.record()
            else if (button === "restart") studio.restart()
            else if (button === "click") studio.toggleMetronome()
        }
    }

    // Audio tracks' recording (#5318): the armed track, its takes, the clips' waveforms
    AudioTakes {
        id: takes
        song: song; engine: studio.engine; folder: studio.folder
        onSay: (text, bad) => studio.say(text, bad)
    }
    readonly property bool audioTrack: track !== null && track.kind === "audio"

    property real grid: 0.25
    property real marker: 0                   // where Play starts from
    property var songList: []
    property string message: ""
    property bool messageBad: false
    property bool showSettings: false
    property bool showScale: false
    property bool showSongs: false
    // The bottom panel's page: the picked track's sound, its effects (#5299), or every track's mix (#5322)
    property string panelPage: "sound"
    readonly property bool effectsPage: panelPage === "effects"
    readonly property bool mixerPage: panelPage === "mixer"
    property string pageBeforeMixer: "sound"  // where x goes back to from the Mixer
    function showPage(p) {
        if (p === "mixer" && panelPage !== "mixer") pageBeforeMixer = panelPage
        panelPage = p
    }
    function toggleMixer() { showPage(mixerPage ? pageBeforeMixer : "mixer") }
    property bool keepSongs: false            // the next song loaded leaves the songs open: one opened for a deleted one
    // However the songs close (a song opened, a new one), the keys come back to the window: a hidden panel kept them,
    // and its d would have moved a song to the trash unseen
    onShowSongsChanged: if (!showSongs) forceActiveFocus()
    readonly property bool recording: recorder.on || takes.recording
    readonly property Item toast: toastCard

    readonly property var project: song.project
    readonly property var track: song.track
    readonly property bool panelOpen: showSettings || showScale || showSongs

    function say(text, bad) { message = text; messageBad = !!bad; messageTimer.restart() }
    Timer { id: messageTimer; interval: 7000; onTriggered: studio.message = "" }

    // ---- The engine

    // A Launchkey's lights (#5298): its pads in the theme's accent and ▶ pulsing red while recording. Sent again when
    // either changes and to an engine started again.
    function sendSurface() {
        studio.engine.send({ cmd: "surface", accent: String(studio.look.accent), recording: recorder.on })
    }
    readonly property var surfaceNow: [String(look.accent), recorder.on]
    onSurfaceNowChanged: sendSurface()

    // The metronome (#5300): a click on each beat while playing (and recording), never in an export
    readonly property bool metronome: prefs.values.metronome === true
    readonly property real metronomeVolume: typeof prefs.values.metronomeVolume === "number"
        ? Math.max(0.1, Math.min(1, prefs.values.metronomeVolume)) : 0.6
    function toggleMetronome() { prefs.set({ metronome: !metronome }) }
    function sendMetronome() { studio.engine.send({ cmd: "metronome", on: metronome, volume: metronomeVolume }) }
    readonly property var metronomeNow: [metronome, metronomeVolume]
    onMetronomeNowChanged: sendMetronome()

    Connections {
        target: studio.engine
        function onStarted() {
            songFiles.restarted()
            studio.sendSurface()
            studio.sendMetronome()
            // The sources to record from, and the songs' folder, which audio clips' files are found in: before the song
            studio.engine.send({ cmd: "inputs", dir: studio.folder })
            if (song.project) {
                // A restarted engine: give it the song again, and save it, as a save sent while it was down was lost
                studio.engine.send({ cmd: "project", project: song.project })
                song.save()
                song.sendMidiTarget()
            }
            songFiles.askSongs()
        }
        function onSaved(path) { hubSync.poke() }
        function onSongs(list) {
            studio.songList = list
            hubSync.poke()      // a rename or a move to the trash: its export follows
            songFiles.songsCame()
            if (song.project) return
            // The first start: the newest song, or the demo for a new user
            if (list.length) studio.engine.send({ cmd: "load", path: list[0].path })
            else studio.engine.send({ cmd: "demo", path: studio.folder + "/First song.studio" })
        }
        function onLoaded(path, project) {
            if (!project.scale) project.scale = { root: 9, mode: "minor" }
            song.open(project, path)
            studio.marker = 0
            studio.replacing = false
            if (studio.demoName) { song.renamed(path, studio.demoName); studio.demoName = "" }
            if (!studio.keepSongs) studio.showSongs = false
            studio.keepSongs = false
        }
        function onExported(path) { studio.say("Exported " + path) }
        function onFailed(message) {
            studio.say(message, true)
            studio.demoName = ""
            if (studio.replacing) { studio.replacing = false; studio.keepSongs = false; studio.newSong(true) }
        }
        function onRebanked() {
            if (song.project) studio.engine.send({ cmd: "project", project: song.project })
            studio.say(studio.engine.soundfont ? "Instruments now play from " + studio.engine.soundfont : "No SoundFont found", !studio.engine.soundfont)
        }
        function onMidi(m) { recorder.midi(m) }
    }
    Timer {
        interval: 3000; running: !studio.engine.ready; repeat: false
        onTriggered: if (!studio.engine.ready) studio.say("The sound engine isn't running: is Studio installed? (nightstudio install)", true)
    }


    // ---- Doing

    function play() {
        if (engine.playing) { stop(); return }
        engine.send({ cmd: "play", from: marker })
    }
    // Enter, as in Logic: from the loop's start when there is a loop (the engine's own test, Project::loop_range), else
    // from the song's start, playing or not. The marker goes there too, so the bar and the next Play agree.
    function restart() {
        const p = project
        const looped = p && p.loopEnd > p.loopStart + 0.01 && p.loopEnd <= p.bars * p.beatsPerBar
        marker = looped ? Math.max(0, p.loopStart) : 0
        engine.send(engine.playing ? { cmd: "locate", beat: marker } : { cmd: "play", from: marker })
    }
    // The marker put at beat b (a click on the bar numbers or a section), the playhead there too while playing
    function seek(b) { marker = b; if (engine.playing) engine.send({ cmd: "locate", beat: b }) }
    function stop() {
        // The take first, so it ends where the song did, not after
        takes.stop()
        engine.send({ cmd: "stop" })
        if (recorder.on) recorder.stop()
    }
    // The MIDI keyboard into the track it plays, and with an audio track armed, a take onto it (#5318)
    function record() {
        if (recorder.on || takes.recording) { stop(); return }
        takes.start(engine.playing ? engine.beat : marker)
        recorder.start()
        if (!engine.playing) engine.send({ cmd: "play", from: marker })
    }
    // a: the picked audio track armed, or no longer
    function toggleArm() { if (audioTrack) takes.toggle(track.id) }
    // b: the clip under the playhead (the marker when stopped) cut there
    function splitClip() {
        if (audioTrack && !lane.splitHere(engine.playing ? engine.beat : marker)) say("No clip at the marker to split")
    }
    function audition(key, vel) {
        if (track) engine.send({ cmd: "noteOn", track: track.id, key: key, vel: vel || 100, secs: 0.3 })
    }

    function uniqueName(base) {
        const names = songList.map(s => s.name)
        let name = base, n = 2
        while (names.indexOf(name) >= 0) name = base + " " + n++
        return name
    }
    function trackMenu(i) { trackList.openMenu(i) }
    function songMenu(i) { return songsPanel.menuFor(i) }

    // Quitting (the window closed, ⌘Q, `nightstudio quit`): what is still to be saved first, then the engine
    function leave() {
        // A take is put on its track and saved first (#5318)
        if (takes.busy) { takes.finish(() => studio.leave()); return }
        if (recorder.on) recorder.stop()
        if (song.saveTimer.running) hubSync.pending = true
        song.flush()
        hubSync.leave()
        engine.quit()
    }

    function newSong(keepPanel) {
        // The song open now keeps its last edit and its recording: neither may land in the new one
        // A take in this song lands in it before the new one takes its place
        if (takes.busy) { if (takes.recording) stop(); takes.finish(() => studio.newSong(keepPanel)); return }
        if (recorder.on) stop()
        song.flush()
        const name = uniqueName("Song")
        // A song's usual frame to start from (#5329): Intro, Verse, Chorus… as sections, changed as the song finds its own
        const p = Object.assign(song.blank(name, engine.programs.length > 0), { bars: Sections.frameBars(), sections: Sections.frame(4) })
        song.open(p, folder + "/" + name + ".studio")
        song.save()
        // Known at once, so the next new song isn't given this name (and saved over it) before the list comes again
        songList = songList.concat([{ name: name, path: folder + "/" + name + ".studio" }])
        marker = 0
        if (!keepPanel) showSongs = false
    }
    // Back to the song as it was opened (#5310): a recording under way stops first, so it doesn't write on after it
    function revert() {
        if (takes.busy) { if (takes.recording) stop(); takes.finish(() => studio.revert()); return }
        if (recorder.on) stop()
        song.revert()
    }
    function exportSong() {
        if (!project) return
        const name = project.name.replace(/[\/\\]/g, "-")
        say("Exporting…")
        engine.send({ cmd: "export", path: folder + "/" + name + ".wav", project: project })
    }
    function openSongs() {
        songFiles.askSongs()
        showSongs = true
    }
    Connections { target: studio.engine; function onSaved(path) { if (studio.showSongs) songFiles.askSongs() } }

    // The open song went to the trash (SongFiles.qml): the newest song left opens in its place, or a new one, the songs
    // staying open; and Undo opens it again, the one in its place saved first
    // replacing: such a load is on its way, and one that fails makes a new song instead, as the window must never
    // stay on the trashed one, where nothing is saved
    property bool replacing: false
    function openOther(gone) {
        const other = songList.find(s => s.path !== gone && songFiles.gone.indexOf(s.path) < 0)
        if (other) { takes.stop(); keepSongs = true; replacing = true; engine.send({ cmd: "load", path: other.path }) }
        else newSong(true)
    }
    function reopen(path) {
        takes.stop()
        song.flush()
        song.save()
        keepSongs = true
        engine.send({ cmd: "load", path: path })
    }
    // The first song a new user gets, written again beside the others under a free name, and opened
    // The engine names it First song inside whatever its file: it takes its file's name, so its Export doesn't share
    // one with the first First song's
    property string demoName: ""
    function demoSong() {
        song.save()
        demoName = uniqueName("First song")
        takes.stop()
        engine.send({ cmd: "demo", path: folder + "/" + demoName + ".studio" })
    }
    SongFiles {
        id: songFiles
        engine: studio.engine; song: song; studio: studio; folder: studio.folder
        onFailed: text => toastCard.show(text, { danger: true })
        onPick: path => songsPanel.pick(path)
    }

    // ---- Keys (KeyHelp.qml lists them)

    // With the songs open, ⌘Z takes back a song moved to the trash while its Undo shows (as Files' does)
    Shortcut { sequences: ["Ctrl+Z", "Meta+Z"]; onActivated: if (!(studio.showSongs && toastCard.act())) song.undo() }
    Shortcut { sequences: ["Ctrl+Shift+Z", "Meta+Shift+Z", "Ctrl+Y"]; onActivated: song.redo() }
    Shortcut { sequences: ["Ctrl+N", "Meta+N"]; onActivated: studio.newSong() }
    Shortcut { sequences: ["Ctrl+O", "Meta+O"]; onActivated: studio.openSongs() }
    Shortcut { sequences: ["Ctrl+E", "Meta+E"]; onActivated: studio.exportSong() }
    Shortcut { sequences: ["Ctrl+,", "Meta+,"]; onActivated: studio.showSettings = !studio.showSettings }
    // ⌘D duplicates the selected notes when there are some (#5278), else the track, as before
    Shortcut {
        sequences: ["Ctrl+D", "Meta+D"]; enabled: !studio.panelOpen
        onActivated: roll.sel.length ? roll.duplicateSelected() : song.duplicateTrack(song.picked)
    }
    Shortcut { sequences: ["Ctrl+A", "Meta+A"]; enabled: !studio.panelOpen; onActivated: roll.selectAll() }
    // ⌘C and ⌘V come as Ctrl+Insert and Shift+Insert (hypr/bindings.lua: copy and paste in every app), Ctrl+C and
    // Ctrl+V as themselves
    Shortcut { sequences: ["Ctrl+C", "Meta+C", "Ctrl+Ins"]; enabled: !studio.panelOpen && roll.sel.length > 0; onActivated: roll.copySelected() }
    // ⌘V pastes a copy linked to the notes copied, ⌘⌥V one of their own (#5323; ⌘⇧V is the desktop's clipboard history)
    Shortcut { sequences: ["Ctrl+V", "Meta+V", "Shift+Ins"]; enabled: !studio.panelOpen && roll.clip.length > 0; onActivated: roll.paste() }
    Shortcut { sequences: ["Ctrl+Alt+V", "Meta+Alt+V"]; enabled: !studio.panelOpen && roll.clip.length > 0; onActivated: roll.pastePlain() }
    Shortcut { sequences: ["Ctrl+Backspace", "Meta+Backspace"]; enabled: !studio.panelOpen; onActivated: song.removeTrack(song.picked) }

    Keys.onPressed: e => {
        c.moved(e)
        if (sheet.shown) { sheet.shown = false; e.accepted = true; return }
        const k = e.key, t = e.text
        // Ctrl ← →: the marker a bar along, from one bar number to the next, selected notes or not (#5354; ⌘ ← → are
        // the desktop's, a window's focus)
        if ((e.modifiers & Qt.ControlModifier) && (k === Qt.Key_Left || k === Qt.Key_Right)) {
            stepMarker(k === Qt.Key_Right ? 1 : -1, true); e.accepted = true; return
        }
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) { sheet.pressed(e); return }
        if (roll.sel.length && selectionKey(e)) { e.accepted = true; return }
        if (audioTrack && lane.sel >= 0 && clipKey(e)) { e.accepted = true; return }
        if (k === Qt.Key_Space) play()
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) restart()   // a field with focus (a name) takes it first
        else if (k === Qt.Key_Home) { marker = 0; if (!engine.playing) engine.send({ cmd: "locate", beat: 0 }) }
        else if (k === Qt.Key_Left || k === Qt.Key_Right) stepMarker(k === Qt.Key_Right ? 1 : -1, (e.modifiers & Qt.ShiftModifier) !== 0)
        else if (k === Qt.Key_Up || t === "k") song.pick(song.picked - 1)
        else if (k === Qt.Key_Down || t === "j") song.pick(song.picked + 1)
        else if (t === "r" || t === "R") record()
        else if (t === "c") toggleMetronome()
        else if (t === "a") toggleArm()
        else if (t === "b") splitClip()
        else if (t === "e") showPage(effectsPage ? "sound" : "effects")
        else if (t === "x") toggleMixer()
        else if (t === "m" && track) song.setTrack(song.picked, { mute: !track.mute })
        else if (t === "s" && track) song.setTrack(song.picked, { solo: !track.solo })
        else if (t === "h" && track) toggleHidden(song.picked)
        else if (t === "l") song.setSong({ loopStart: 0, loopEnd: 0 })
        else if (t === "L") sectionStrip.loopAt(engine.playing ? engine.beat : marker)
        else if (t === "n") newSong()               // the apps' shared n (kit/SharedKeys.js), as ⌘N
        else if (t >= "1" && t <= "4") grid = [1, 0.5, 0.25, 0.125][parseInt(t) - 1]
        else if (t === "+" || t === "=") roll.zoomBy(1)
        else if (t === "-") roll.zoomBy(-1)
        else { sheet.pressed(e); return }
        e.accepted = true
    }

    // With notes selected, the arrows move them instead of picking a track, and Delete, ⌫ and Esc are theirs (#5278)
    function selectionKey(e) {
        const k = e.key, shift = (e.modifiers & Qt.ShiftModifier) !== 0
        if (k === Qt.Key_Left || k === Qt.Key_Right) roll.nudge(k === Qt.Key_Right ? 1 : -1)
        else if (k === Qt.Key_Up || k === Qt.Key_Down) roll.transpose(k === Qt.Key_Up ? 1 : -1, shift)
        else if (k === Qt.Key_Delete || k === Qt.Key_Backspace) roll.deleteSelected()
        else if (k === Qt.Key_Escape) roll.clearSelection()
        else if (e.text === "u") { if (!roll.unlinkSelected()) say("No linked copy selected") }
        else return false
        return true
    }

    // ← → with nothing selected (#5354): the marker a grid step along (⇧: a bar), kept in sight; playing, playback jumps
    function stepMarker(dir, bar) {
        const p = project, size = bar ? (p ? p.beatsPerBar : 4) : grid
        marker = Playhead.step(engine.playing ? engine.beat : marker, dir, size, song.beats)
        if (engine.playing) engine.send({ cmd: "locate", beat: marker })
        const view = audioTrack ? lane : roll
        view.reveal(marker)
    }

    // h, the track's menu and the eye on its row (#5348): the track's notes out of the faint background behind the
    // others', or back. Said, as nothing changes on the picked track's own roll.
    function toggleHidden(i) {
        const t = project ? project.tracks[i] : null
        if (!t) return
        song.toggleHidden(i)
        say(t.hidden ? t.name + " shows behind the other tracks again" : t.name + " no longer shows behind the other tracks")
    }

    // A picked clip on an audio track's lane: Delete and ⌫ delete it, Esc lets it go (#5318)
    function clipKey(e) {
        if (e.key === Qt.Key_Delete || e.key === Qt.Key_Backspace) lane.deleteSelected()
        else if (e.key === Qt.Key_Escape) lane.sel = -1
        else return false
        return true
    }

    // ---- The window

    RowLayout {
        id: content
        anchors.fill: parent
        spacing: 0
        AppPointer { c: studio.look }

        TrackList {
            id: trackList
            Layout.preferredWidth: 210
            c: studio.look
            tracks: studio.project ? studio.project.tracks : []
            picked: song.picked
            midiPorts: studio.engine.midiPorts
            recording: studio.recording
            armed: takes.armed
            onPick: i => { song.pick(i); studio.forceActiveFocus() }
            onRename: (i, name) => { song.setTrack(i, { name: name }); studio.forceActiveFocus() }
            onAdd: kind => song.addTrack(kind)
            onMenu: (row, pos, i) => trackMenu.openAt(row, pos, i)
            onUnhide: i => { studio.toggleHidden(i); studio.forceActiveFocus() }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Transport {
                Layout.fillWidth: true
                Layout.preferredHeight: 62
                c: studio.look
                project: studio.project
                beat: studio.engine.playing ? studio.engine.beat : studio.marker
                playing: studio.engine.playing
                recording: studio.recording
                canRecord: studio.engine.midiPorts.length > 0 || takes.canRecord
                grid: studio.grid
                onPlay: studio.play()
                onStop: studio.stop()
                onRestart: studio.restart()
                onRecord: studio.record()
                metronome: studio.metronome
                metronomeVolume: studio.metronomeVolume
                onToggleMetronome: studio.toggleMetronome()
                onSetMetronomeVolume: v => prefs.set({ metronomeVolume: v })
                onSetGrid: g => studio.grid = g
                onOpenScale: studio.showScale = true
                onOpenSettings: studio.showSettings = true
                onOpenSongs: studio.openSongs()
                onExportSong: studio.exportSong()
                onUndo: song.undo()
                onRedo: song.redo()
            }

            // The song's sections over the roll's or the lane's bar numbers (#5329)
            SectionStrip {
                id: sectionStrip
                Layout.fillWidth: true
                Layout.preferredHeight: 26
                c: studio.look
                song: song
                view: studio.audioTrack ? lane : roll
                leftW: studio.audioTrack ? lane.gutterW : roll.keysW
                onPicked: (s, e) => { studio.seek(s); if (!studio.audioTrack) roll.selectRange(s, e); studio.forceActiveFocus() }
                onTold: text => studio.say(text)
                onLoopSet: (s, e) => song.setSong({ loopStart: s, loopEnd: e })
                // A clip picked by its index would be another after a move cut and sorted the clips
                onArranged: lane.sel = -1
                onFinished: studio.forceActiveFocus()
            }

            // The pencil's roll, or an audio track's lane: the message line over either
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                PianoRoll {
                    id: roll
                    anchors.fill: parent
                    visible: !studio.audioTrack
                    c: studio.look
                    track: studio.track
                    // The other melodic tracks' notes, faint behind this one's: a melody drawn against the bass and chords
                    ghosts: studio.track && studio.track.kind !== "drums"
                            ? song.background("drums").map(t => ({ notes: t.notes, color: TrackColors.of(c.primary, t.id) })) : []
                    noteColor: studio.track ? TrackColors.of(c.primary, studio.track.id) : c.primary
                    drumList: studio.engine.drumRows
                    root: studio.project && studio.project.scale ? studio.project.scale.root : 0
                    scale: studio.project && studio.project.scale ? studio.project.scale.mode : "chromatic"
                    grid: studio.grid
                    beats: song.beats
                    beatsPerBar: studio.project ? studio.project.beatsPerBar : 4
                    loopStart: studio.project ? studio.project.loopStart : 0
                    loopEnd: studio.project ? studio.project.loopEnd : 0
                    playBeat: studio.engine.playing ? studio.engine.beat : studio.marker
                    playing: studio.engine.playing
                    marker: studio.marker
                    onCommit: notes => song.setNotes(song.picked, notes, true)
                    onCommitLinked: t => song.setLinked(song.picked, t)
                    onMessage: text => studio.say(text)
                    onAudition: (key, vel) => studio.audition(key, vel)
                    onSeek: b => studio.seek(b)
                    onSetLoop: (s, e) => song.setSong({ loopStart: s, loopEnd: e })
                }

                // An audio track's clips and their waveforms, in the roll's place (#5318)
                AudioLane {
                    id: lane
                    anchors.fill: parent
                    visible: studio.audioTrack
                    c: studio.look
                    takes: takes
                    track: studio.audioTrack ? studio.track : null
                    tempo: studio.project ? studio.project.tempo : 110
                    tint: studio.track ? TrackColors.of(c.primary, studio.track.id) : c.primary
                    // Every other track's notes, the drums' too: a take is sung or played against all of them
                    ghosts: studio.audioTrack
                            ? song.background("audio").map(t => ({ notes: t.notes || [], color: TrackColors.of(c.primary, t.id) })) : []
                    grid: studio.grid
                    beats: song.beats
                    beatsPerBar: studio.project ? studio.project.beatsPerBar : 4
                    loopStart: studio.project ? studio.project.loopStart : 0
                    loopEnd: studio.project ? studio.project.loopEnd : 0
                    playBeat: studio.engine.playing ? studio.engine.beat : studio.marker
                    playing: studio.engine.playing
                    marker: studio.marker
                    armed: studio.track !== null && takes.armed === studio.track.id && studio.engine.armed === takes.armed
                    inputPeak: armed ? studio.engine.inputPeak : 0
                    onCommit: clips => song.setClips(song.picked, clips)
                    onGestureBegin: song.beginGesture()
                    onGestureEnd: song.endGesture()
                    onTold: text => studio.say(text)
                    onSeek: b => studio.seek(b)
                    onSetLoop: (s, e) => song.setSong({ loopStart: s, loopEnd: e })
                }

                Text {
                    visible: studio.message !== "" || studio.engine.mismatch || (studio.engine.ready && !studio.engine.audioOk)
                    anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 12
                    anchors.rightMargin: roll.cornerWidth - roll.cornerMargin + 12   // left of the zoom buttons (#5314)
                    anchors.bottomMargin: roll.cornerMargin + 7                      // on their middle's line
                    // Within the roll's grid (not over the key column), wrapped: the engine's errors can be long (ALSA's)
                    width: Math.min(implicitWidth, parent.width - 24 - roll.cornerWidth - roll.keysW)
                    wrapMode: Text.Wrap; horizontalAlignment: Text.AlignRight
                    // A message passes; an engine of another protocol stays said until it is rebuilt (#5184)
                    text: studio.message !== "" ? studio.message
                        : studio.engine.mismatch ? "The sound engine is from another version: run nightstudio install to build it again"
                        : "No sound output: " + studio.engine.audioError
                    font.family: c.font; font.pixelSize: Theme.size.body
                    color: studio.messageBad || studio.message === "" ? c.danger : c.accent
                }
            }

            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: c.divider }

            BottomPanel {
                id: bottomPanel
                Layout.fillWidth: true
                Layout.fillHeight: false
                Layout.preferredHeight: 236
                Layout.maximumHeight: 236
                Layout.margins: 16
                studio: studio
                song: song
                recorder: recorder
                takes: takes
            }
        }
    }

    SongPanel {
        behind: content
        visible: studio.showSettings && studio.project !== null
        c: studio.look
        project: studio.project
        canRevert: visible && song.rev >= 0 && song.differsFromOpened()
        onEdit: changes => song.setSong(changes)
        onRename: name => songFiles.rename(song.path, name)
        onRevert: studio.revert()
        onStarted: song.beginGesture()
        onFinished: song.endGesture()
        onDone: { studio.showSettings = false; studio.forceActiveFocus() }
    }
    ScalePanel {
        behind: content
        visible: studio.showScale
        c: studio.look
        scale: studio.project && studio.project.scale ? studio.project.scale : ({ root: 0, mode: "chromatic" })
        onEdit: s => song.setSong({ scale: s })
        onDone: { studio.showScale = false; studio.forceActiveFocus() }
    }
    SongsPanel {
        id: songsPanel
        behind: content
        visible: studio.showSongs
        c: studio.look
        songs: studio.songList
        current: song.path
        folder: studio.folder
        hubOn: hubSync.on
        hubSet: hubSync.hubSet
        hubError: hubSync.error
        onHubToggled: on => hubSync.setOn(on)
        // A take recording ends first: the engine answers it before the song it loads, so it lands in this one
        onOpen: path => { takes.stop(); song.save(); studio.engine.send({ cmd: "load", path: path }) }
        onNewSong: { song.save(); studio.newSong() }
        onDemoSong: studio.demoSong()
        onDuplicate: path => songFiles.duplicate(path)
        onRename: (path, name) => songFiles.rename(path, name)
        onTrash: path => songFiles.trash(path)
        onDone: { studio.showSongs = false; studio.forceActiveFocus() }
    }

    TrackMenu {
        id: trackMenu
        c: studio.look
        song: song
        onRenameAsked: i => trackList.editing = i
        onHideAsked: i => studio.toggleHidden(i)
    }

    KeySheet { id: sheet; c: studio.look; groups: keyHelp.groups }
    AppToast { id: toastCard; c: studio.look }
}
