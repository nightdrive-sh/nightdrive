import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "sections.js" as Sections
import "mix.js" as Mix
import "notefx.js" as NoteFx

// Studio's window, inside: the tracks on the left, the transport over the pencil's roll, and the picked track's sound
// (its synth, FM synth, kit or instrument, and its mix) below. It holds the song (Song.qml) and talks to the engine (Engine.qml,
// given by shell.qml); the parts it lays out only show and signal.
Item {
    id: studio
    required property QtObject engine
    required property string folder           // where songs are kept (~/Music/Studio)
    readonly property QtObject look: c
    readonly property Item pianoRoll: editView.roll   // for shell.qml's checks over IPC
    readonly property QtObject knobs: recorder   // the same: a MIDI keyboard's knob turned without one, and the notes being recorded (EditView, #5379)
    readonly property QtObject songModel: song   // the same: FramePerf's measured edits (#5317)
    readonly property QtObject audioTakes: takes // the same: arming and the takes (#5318)
    readonly property Item audioLane: editView.lane
    readonly property Item sections: sectionStrip   // the same: the song's sections (#5329)
    focus: true

    AppLook { id: c; compact: studio.width < 900 }     // a small window: less room at the edges, as the other apps' (#5898)
    KeyHelp { id: keyHelp }
    Song { id: song; engine: studio.engine; folder: studio.folder }
    // Studio's own settings, the same on every machine (docs/sync.md): the metronome is how one works, not part of a
    // song, so it is kept here rather than in the .studio file, where turning it on would be an edit to undo and save
    NdSettings { id: prefs; area: "studio" }
    // Each song exported for the Hub a minute after its edits, for Companion's Studio view (#5328)
    HubSync { id: hubSync; objectName: "hubSync"; folder: studio.folder; prefs: prefs }
    Recorder {
        id: recorder; song: song; engine: studio.engine; grid: studio.grid; counting: studio.counting; marker: studio.marker
        // On the Effects page the hardware's knobs turn the picked effect's, Shift + Track ◀ ▶ pick another (#5321)
        effectsShown: studio.effectsPage && studio.track !== null
        // On the Master's page they turn the master's picked effect (#5382)
        masterShown: studio.masterPage
        // On the Mixer page knobs 1–2 turn the picked track's Volume and Pan (#5423)
        mixerShown: studio.mixerPage
        effect: bottomPanel.effectsPanel.picked
        onStepEffect: d => bottomPanel.effectsPanel.step(d)
        // The Launchkey's ▲ ▼ picked another of the synth's rows: its name a moment (#5364)
        onRowShown: (name, n, of) => studio.say(name + " " + n + "/" + of + ": the keyboard's knobs turn its tile")
        // ▲ ▼ on a drum track: the kit picked, named and heard as a pick from its list is (#5374)
        // ▶ by the pads, Shift + ◀ ▶ on a Komplete Kontrol A: the page before or after, in the tabs' order
        onStepPage: d => studio.stepPage(d)
        onKitShown: (name, n, of) => { studio.say("Kit " + name + " " + n + "/" + of); studio.hearChange(36) }
        // Capture MIDI + knobs 1–4 (#5368): the track's mix, which may not be on screen, said as it turns
        onMixTurned: (t, k, raw, caught) => {
            const d = Mix.LIST.find(x => x.k === k)
            studio.say(t.name + ": " + d.label + " " + Mix.shown(k, raw) + (caught ? "" : ", the knob takes it once turned there"))
        }
        // A Launchkey's buttons (#5288): Play as Space, Stop only stops (twice: silence), Shift+Play as Enter
        onTransport: button => {
            if (button === "play") studio.play()
            else if (button === "stop") studio.stop()
            else if (button === "record") keyboardRec.again()     // ⇧ Rec: stop, and record after the count-in
            else if (button === "punch") keyboardRec.punch()      // Rec alone: in or out as it plays (#5428)
            else if (button === "restart") studio.restart()
            else if (button === "click") studio.toggleMetronome()
            else if (button === "quantize") keys.quantize()       // Quantise, as q (#5371)
            else if (button === "humanize") keys.humanize()       // with Capture MIDI held, as ⇧Q
            else if (button === "undo") song.undo()                // a Komplete Kontrol A's Undo, with Shift redo (#5416)
            else if (button === "redo") song.redo()
        }
    }

    // A keyboard's Rec and ⇧ Rec (#5428): punch in and out as the song plays on, and a take again after the count-in
    KeyboardRec { id: keyboardRec; studio: studio; engine: studio.engine; recorder: recorder; takes: takes }

    // The control surface on an iPad, through Companion (#5726)
    RemoteControl { studio: studio; song: song; engine: studio.engine; recorder: recorder; takes: takes }

    // Audio tracks' recording (#5318): the armed track, its takes, the clips' waveforms
    AudioTakes {
        id: takes
        song: song; engine: studio.engine; folder: studio.folder
        counting: studio.counting
        onSay: (text, bad) => studio.say(text, bad)
        onCut: keyboardRec.cut()
        onLate: name => { if (recorder.on) studio.say(name + " is armed: record again to take onto it", true) }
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
    // The bottom panel's height: what the synth's rows need (#5364), a little more in a tall window, the roll keeping
    // the rest. A short window gives the panel less (its pages scroll), so the transport, the sections and a few of the
    // roll's rows stay over it (#5384): at 330 the panel took a 440 px window whole, the roll and its zoom buttons
    // squeezed under the transport
    readonly property int topMin: 220          // the transport, the sections, the ruler and a few rows
    readonly property int panelMin: 216        // its tabs and a Mixer column whole, with the bar under the columns
    readonly property int panelHeight: Math.round(Math.max(panelMin, Math.min(Math.max(330, Math.min(520, height * 0.52)),
                                                                              height - topMin - 25)))   // 25: its margins
    readonly property bool effectsPage: panelPage === "effects"
    readonly property bool mixerPage: panelPage === "mixer"
    // The master's effects (#5382): the Effects page for the song's own chain, opened from the Mixer's Master column
    readonly property bool masterPage: panelPage === "master"
    property string pageBeforeMixer: "sound"  // where x goes back to from the Mixer
    function showPage(p) {
        if (p === "mixer" && panelPage !== "mixer" && !masterPage) pageBeforeMixer = notesPage ? "effects" : panelPage
        // Another page: the effect functions edit the track's own chain again
        if (p !== "notes") song.noteFx = 0
        panelPage = p
    }
    // The bottom panel's pages as its tabs show them (#5426): Sound, Effects, Mixer, then the one open on its own (a note
    // group's, the Master's), which is there only while it shows, so a step from it leaves it for good. Round at the
    // ends, as the Launchkey's ▶ always went. The page turned to is named a moment on the keyboard's display.
    readonly property var pageOrder: ["sound", "effects", "mixer"].concat(notesPage || masterPage ? [panelPage] : [])
    function stepPage(d) {
        const n = pageOrder.length
        const p = pageOrder[((pageOrder.indexOf(panelPage) + d) % n + n) % n]
        showPage(p)
        recorder.showPageName(p.charAt(0).toUpperCase() + p.slice(1))
    }
    // ---- The notes' own effects (#5367, notefx.js): a group's tab, the "notes" page, shows its chain as the Effects
    // page does the track's. It goes when another track is picked, or the group does (its notes deleted, an undo).
    readonly property bool notesPage: panelPage === "notes"
    readonly property var noteGroup: notesPage && track ? NoteFx.byId(track, song.noteFx) : null
    onNoteGroupChanged: if (notesPage && !noteGroup) showPage("effects")
    Connections { target: song; function onPickedChanged() { if (studio.notesPage) studio.showPage("effects") } }
    function openNoteFx(id) {
        song.noteFx = id
        panelPage = "notes"
    }
    // f with notes selected: the effect they all share opened, or else a new one of their own, its tab opened with the
    // effect menu, as + Effect there (an empty group the menu left stays until its tab's Remove or an undo)
    function noteEffect() {
        const roll = pianoRoll
        if (!track || audioTrack || !roll.sel.length) return
        const shared = NoteFx.common(roll.work, roll.sel)
        if (shared) return openNoteFx(shared)
        const id = song.addNoteFx(song.picked, roll.sel, "", "")
        if (!id) return
        openNoteFx(id)
        Qt.callLater(() => bottomPanel.effectsPanel.openAdd())
    }
    function toggleMixer() { showPage(mixerPage ? pageBeforeMixer : "mixer") }
    property bool keepSongs: false            // the next song loaded leaves the songs open: one opened for a deleted one
    // However the songs close (a song opened, a new one), the keys come back to the window: a hidden panel kept them,
    // and its d would have moved a song to the trash unseen
    onShowSongsChanged: if (!showSongs) forceActiveFocus()
    readonly property bool recording: (recorder.on || takes.recording) && !counting
    // Whether Record has a place here: a MIDI keyboard, or an audio track picked or armed
    readonly property bool canRecord: engine.midiPorts.length > 0 || takes.canRecord || audioTrack
    readonly property string noTake: keyboardRec.noTake
    readonly property Item toast: toastCard

    readonly property var project: song.project
    readonly property var track: song.track
    readonly property bool panelOpen: showSettings || showScale || showSongs

    signal troubled(string text)              // something went wrong: told on an iPad's control surface too (#5767)
    function say(text, bad) {
        message = text; messageBad = !!bad; messageTimer.restart()
        if (bad) troubled(text)
    }
    Timer { id: messageTimer; interval: 7000; onTriggered: studio.message = "" }

    // ---- The engine

    // A Launchkey's lights (#5298): its pads in the theme's accent and ▶ pulsing red while recording; a Komplete Kontrol
    // A's display (#5416). Sent again when any changes and to an engine started again.
    function sendSurface() {
        studio.engine.send({ cmd: "surface", accent: String(studio.look.accent), recording: recorder.on,
                             display: recorder.display })
    }
    readonly property var surfaceNow: [String(look.accent), recorder.on, JSON.stringify(recorder.display)]
    onSurfaceNowChanged: sendSurface()

    // The metronome (#5300): a click on each beat while playing (and recording), never in an export
    readonly property bool metronome: prefs.values.metronome === true
    readonly property real metronomeVolume: typeof prefs.values.metronomeVolume === "number"
        ? Math.max(0.1, Math.min(1, prefs.values.metronomeVolume)) : 0.6
    function toggleMetronome() { prefs.set({ metronome: !metronome }) }
    // Recording's count-in (#5378): bars of clicks before Record starts, Studio's own setting as the metronome is
    // (0 Off, 1, 2; 1 when never set). Counted only from a stop: Record while playing punches in at once.
    readonly property int countIn: [0, 1, 2].indexOf(prefs.values.countIn) >= 0 ? prefs.values.countIn : 1
    function setCountIn(bars) { prefs.set({ countIn: bars }) }
    // The roll's tool (#5381): Draw (a click makes a note) or Select (a click picks one, a drag on the empty grid boxes
    // some), the same on drums and keys; Studio's own setting, kept between opens (Draw when never set)
    readonly property string tool: prefs.values.rollTool === "select" ? "select" : "draw"
    function setTool(t) { if (t !== tool) prefs.set({ rollTool: t === "select" ? "select" : "draw" }) }
    property bool counting: false
    property real countTo: 0                  // the beat the count leads up to, where recording begins
    // The count shown: the bar's beats left before the start, 4 3 2 1 (each bar of two counted down so)
    readonly property int countLeft: {
        if (!counting) return 0
        const bpb = project ? project.beatsPerBar : 4
        const now = engine.counting ? engine.beat : countTo - countIn * bpb
        const left = Math.max(1, Math.ceil(countTo - now - 1e-6))
        return (left - 1) % bpb + 1
    }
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
                song.sendMidiTarget(true)
            }
            songFiles.askSongs()
        }
        function onSaved(path) { hubSync.poke() }
        function onSongs(list) {
            studio.songList = list
            hubSync.poke()      // a rename or a move to the trash: its export follows
            songFiles.songsCame()
            if (song.project) return
            // The first start: the song open before a restart or a crash (StudioKeep), else the newest, or the demo for a new user
            if (!list.some(s => s.path === studio.wanted)) studio.wanted = ""
            if (list.length) studio.engine.send({ cmd: "load", path: studio.wanted || list[0].path })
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
            // The song from before can't be read: the newest other one
            if (!song.project && studio.wanted) {
                const other = studio.songList.find(s => s.path !== studio.wanted)
                studio.wanted = ""
                if (other) studio.engine.send({ cmd: "load", path: other.path })
            }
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
        if (engine.playing || counting) { stop(); return }
        engine.send({ cmd: "play", from: marker })
    }
    // Enter, as in Logic: from the loop's start when there is a loop (the engine's own test, Project::loop_range), else
    // from the song's start, playing or not. The marker goes there too, so the bar and the next Play agree.
    function restart() {
        const p = project
        const looped = p && p.loopEnd > p.loopStart + 0.01 && p.loopEnd <= p.bars * p.beatsPerBar
        marker = looped ? Math.max(0, p.loopStart) : 0
        // In a count-in the engine records from there at once; told here, as its `counting` may never have been heard on
        engine.send(engine.playing || counting ? { cmd: "locate", beat: marker } : { cmd: "play", from: marker })
        counting = false
    }
    // The marker put at beat b (a click on the bar numbers or a section), the playhead there too while playing
    function seek(b) { marker = b; if (engine.playing) engine.send({ cmd: "locate", beat: b }) }
    property bool stopping: false             // told to stop, the engine not yet saying it has
    function stop() {
        stopping = engine.playing
        keyboardRec.waiting = false
        // The take first, so it ends where the song did, not after
        takes.stop(counting)
        engine.send({ cmd: "stop" })
        if (recorder.on) recorder.stop()
        counting = false
    }
    // The MIDI keyboard into the track it plays, and with an audio track armed, a take onto it (#5318)
    // From a stop with a count-in set (#5378), the song plays from that many bars before the marker (clicks only before
    // the song's start) and recording begins on the marker, the loop's start if the marker is past the loop. The
    // engine's take starts exactly there; a MIDI note played during the count isn't recorded, unless the grid snaps
    // it onto the start (Recorder.qml). Stop or Esc during it records nothing.
    function record() {
        if (counting || recorder.on || takes.recording) { stop(); return }
        if (stopping) keyboardRec.afterStop()
        else if (engine.playing) keyboardRec.punchIn()
        else keyboardRec.fromStop()
    }
    // Record's start from a stop: the count-in, or at once without one (a keyboard's ⇧ Rec while playing comes here
    // once the song has stopped, KeyboardRec.qml)
    function recordFromMarker() {
        // An engine older than the count-in (protocol 12) would play at once and never say the count is over
        if (countIn === 0 || engine.engineProtocol < 12) {
            takes.start(marker)
            recorder.start(-1)
            engine.send({ cmd: "play", from: marker })
            return
        }
        const p = project
        // Where the engine plays round (Project::loop_range): the loop, else the whole song. A marker at or past its end
        // (a song made shorter keeps the marker) would never be reached: the count leads to its start instead
        const looped = p && p.loopEnd > p.loopStart + 0.01 && p.loopEnd <= p.bars * p.beatsPerBar
        const [ls, le] = looped ? [p.loopStart, p.loopEnd] : [0, p ? p.bars * p.beatsPerBar : 0]
        countTo = marker >= le ? ls : marker
        counting = true
        takes.start(countTo)
        recorder.start(countTo)
        engine.send({ cmd: "play", from: countTo, countIn: countIn * (p ? p.beatsPerBar : 4) })
    }
    // The count ends when the engine says it has (its pos events' counting going false while it plays); an engine that
    // stopped by itself (restarted) ends it too
    Connections {
        target: studio.engine
        function onCountingChanged() { if (!studio.engine.counting && studio.engine.playing) studio.counting = false }
        function onPlayingChanged() { studio.stopping = false; if (!studio.engine.playing) studio.counting = false }
    }
    // a: the picked audio track armed, or no longer
    function toggleArm() { if (audioTrack) takes.toggle(track.id) }
    // b: the clip under the playhead (the marker when stopped) cut there
    function splitClip() {
        if (audioTrack && !editView.lane.splitHere(engine.playing ? engine.beat : marker)) say("No clip at the marker to split")
    }
    // A preview note of an edit (a note drawn, clicked, dragged or stretched in the roll; a sound's change): none while
    // the song plays or records, which already lets you hear it, and a short note over it only muddles it (#5432)
    // A note with its own effect (fx, its group's id) is heard through it, as the song plays it (#5373)
    function audition(key, vel, fx) {
        if (track && !engine.playing) playKey(key, vel, fx)
    }
    // A key of the roll's own keyboard clicked: played as a MIDI keyboard's key is, playing or not
    function playKey(key, vel, fx) {
        if (track) engine.send({ cmd: "noteOn", track: track.id, key: key, vel: vel || 100, secs: 0.3, fx: fx || 0 })
    }
    // A sound's change heard (a knob, a preset, a kit, a page of it): a preview note, but not while a MIDI keyboard's
    // key is down on the track, which already lets you hear the change and the preview only muddles it (#5375)
    function hearChange(key) {
        if (track && !recorder.sounding(track.id)) audition(key, 100)
    }

    function uniqueName(base) {
        const names = songList.map(s => s.name)
        let name = base, n = 2
        while (names.indexOf(name) >= 0) name = base + " " + n++
        return name
    }
    function trackMenu(i) { trackList.openMenu(i) }
    function songMenu(i) { return songsPanel.menuFor(i) }

    // The user's own close (the window's, ⌘Q): the next start opens the newest song at its start (StudioKeep)
    signal closedByUser()
    function close() { closedByUser(); leave() }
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
    property string wanted: ""                // the song to open at the start (StudioKeep)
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
        id: songFiles; objectName: "songFiles"
        engine: studio.engine; song: song; studio: studio; folder: studio.folder
        onFailed: text => toastCard.show(text, { danger: true })
        onPick: path => songsPanel.pick(path)
    }

    // ---- Keys (StudioKeys.qml; KeyHelp.qml lists them)
    StudioKeys { id: keys; objectName: "studioKeys"; studio: studio; song: song; roll: editView.roll; lane: editView.lane; sheet: sheet; sections: sectionStrip; songs: songsPanel }

    // h, the track's menu and the eye on its row (#5348): the track's notes out of the faint background behind the
    // others', or back. Nothing is said: the crossed-out eye on the track's row shows it (#5357).
    function toggleHidden(i) {
        if (project && project.tracks[i]) song.toggleHidden(i)
    }

    // ---- The window

    // The track list and the roll over the bottom panel, which takes the window's whole width (#5365): its pages have
    // the room the sidebar's column would leave empty under the list
    ColumnLayout {
        id: content
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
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
                    counting: studio.counting
                    countLeft: studio.countLeft
                    countIn: studio.countIn
                    onSetCountIn: bars => studio.setCountIn(bars)
                    canRecord: studio.canRecord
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
                    tool: studio.tool
                    onSetTool: t => { studio.setTool(t); studio.forceActiveFocus() }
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
                    view: studio.audioTrack ? editView.lane : editView.roll
                    leftW: studio.audioTrack ? editView.lane.gutterW : editView.roll.keysW
                    onPicked: (s, e) => { studio.seek(s); if (!studio.audioTrack) editView.roll.selectRange(s, e); studio.forceActiveFocus() }
                    onTold: text => studio.say(text)
                    onLoopSet: (s, e) => song.setSong({ loopStart: s, loopEnd: e })
                    // A clip picked by its index would be another after a move cut and sorted the clips
                    onArranged: editView.lane.sel = -1
                    onFinished: studio.forceActiveFocus()
                }

                // The pencil's roll, or an audio track's lane, and the message line (EditView.qml)
                EditView {
                    id: editView
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    studio: studio; song: song; takes: takes
                }
            }
        }

        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: c.divider }

        BottomPanel {
            id: bottomPanel
            Layout.fillWidth: true
            Layout.fillHeight: false
            Layout.preferredHeight: studio.panelHeight
            Layout.maximumHeight: studio.panelHeight
            Layout.margins: 16
            Layout.topMargin: 8
            studio: studio
            song: song
            recorder: recorder
            takes: takes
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
