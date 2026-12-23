import QtQuick
import "clips.js" as Clips

// Recording onto audio tracks (#5318), the window's side: which track is armed (one at a time: its input opened by the
// engine, its level shown), a take started and stopped with the song's Record, and the take put on its track as a clip
// when the engine says it is written (one undo step, over whatever it was recorded over). The takes are WAV files in the
// songs' folder's Audio/, named for the song and the track. Arming is how one works, not part of the song: it isn't
// saved, and a song opened or the track deleted disarms it. The clips' waveforms come from the engine (peaks), one
// request per file, kept here.
QtObject {
    id: takes
    required property QtObject song
    required property QtObject engine
    required property string folder
    signal say(string text, bool bad)
    signal cut()                              // a take ended, or never began, without Stop or Record (#5767)
    signal late(string name)                  // a track armed: a Record already on doesn't take onto it
    property bool counting: false             // Record's count-in is under way (Studio)

    property int armed: -1                    // the armed track's id, as the window wants it (-1: none)
    property bool recording: false
    property bool ending: false               // stopped, its `recorded` not come yet
    readonly property bool busy: recording || ending
    property int song0: -1                    // the song it is recorded in (Song.opens): it lands in that one only
    property var after: []                    // what waits for the take to be put down (finish)
    property real from: 0                     // where the take began, for the clip drawn growing while it records
    property var waves: ({})                  // file → { every, peaks, secs }
    property int wavesRev: 0
    property var asked: ({})                  // files whose waveform was asked for: changed in place, as a view's
                                              // drawing asks, and a change there must not draw it again

    readonly property bool canRecord: armed >= 0 && engine.armed === armed

    function trackIndex(id) {
        const ts = song.project ? song.project.tracks : []
        for (let i = 0; i < ts.length; i++) if (ts[i].id === id) return i
        return -1
    }
    function inputOf(t) { return t && t.input ? t.input : { node: "", stereo: false, channel: 1 } }

    // Track id armed (or disarmed, -1), its input sent to the engine. A take recording ends first.
    function arm(id) {
        const was = recording
        if (was) stop(counting)
        armed = id
        send()
        if (was) cut()
        const i = trackIndex(armed)
        if (i >= 0) late(song.project.tracks[i].name)
    }
    function toggle(id) { arm(armed === id ? -1 : id) }
    function send() {
        const i = trackIndex(armed)
        if (armed >= 0 && i < 0) armed = -1
        arming++
        engine.send(armed >= 0 ? { cmd: "arm", track: armed, input: inputOf(song.project.tracks[i]) }
                               : { cmd: "arm", track: null })
    }
    // Arms sent and not answered yet: the engine answers each in turn, an input that doesn't open after seconds, and that
    // error is no word on a track armed since
    property int arming: 0
    // The armed track's input changed (its source, mono or stereo, its channel): opened again with it
    property string armedInput: {
        const i = trackIndex(armed)
        return i >= 0 ? JSON.stringify(inputOf(song.project.tracks[i])) : ""
    }
    onArmedInputChanged: if (armed >= 0) { if (armedInput === "") arm(-1); else send() }
    property Connections songWatch: Connections {
        target: takes.song
        // Another song: nothing armed in it (a rename keeps it)
        function onOpensChanged() { if (takes.armed >= 0) takes.arm(-1) }
    }

    property bool begun: false                // the engine has its file open
    property bool failed: false               // the disk refused it, and that has been said
    // A take into the armed track, from where the song plays next
    function start(beat) {
        if (!canRecord) return false
        const t = song.project.tracks[trackIndex(armed)]
        from = beat
        cancelled = false
        begun = failed = false
        song0 = song.opens
        recording = true
        engine.send({ cmd: "record", path: folder + "/Audio/" + Clips.safe(song.project.name) + " - " + Clips.safe(t.name) + ".wav" })
        return true
    }
    // cancel: stopped during the count-in (#5378), when nothing was meant to be recorded yet: no word that nothing was
    property bool cancelled: false
    function stop(cancel) {
        if (!recording) return
        cancelled = cancel === true
        recording = false
        ending = true
        endWait.restart()
        engine.send({ cmd: "recordStop" })
    }
    // `then` once the take is on its track and saved: before another song takes this one's place, or the window quits.
    // A load needs no wait: the engine answers recordStop before it reads the next song.
    function finish(then) {
        stop()
        if (!ending) { then(); return }
        after = after.concat([then])
    }
    function ended() {
        ending = false
        endWait.stop()
        const a = after
        after = []
        for (const f of a) f()
    }
    // An engine that never answers doesn't hold the window: on without the clip (its file is kept)
    property Timer endWait: Timer { interval: 3000; onTriggered: takes.ended() }

    // The take as a clip on its track, over what it covers there; the loop's end (or the song's) ends it
    function add(m) {
        if (m.error) { failed = true; say("The take couldn't be written on (" + m.error + "): what was written is kept", true) }
        // Another song open by now: the take stays a file only, never a clip on that song's track of the same id
        if (song0 !== song.opens) { if (m.len > 0) say("The take is kept in " + rel(m.path) + ", outside the song" + (m.error ? " (it couldn't be written on: " + m.error + ")" : ""), true); return }
        const i = trackIndex(m.track)
        if (i < 0) return
        const p = song.project
        const limit = p.loopEnd > p.loopStart + 0.01 && p.loopEnd <= song.beats ? p.loopEnd : song.beats
        const c = Clips.fromTake(m, folder, limit, p.tempo)
        if (!c) { if (!cancelled && !failed) say("Nothing was recorded: the song didn't play", true); return }
        song.setClips(i, Clips.place(p.tracks[i].clips || [], c, p.tempo))
        // Saved now: a song opened or the window closed next mustn't lose it
        song.flush()
        forget(c.file)
        if (m.dropped > 0) say("The disk fell behind: " + m.dropped + " samples of the take were lost", true)
    }

    property Connections engineWatch: Connections {
        target: takes.engine
        function onRecorded(m) { takes.recording = false; takes.add(m); takes.ended() }
        // The disk refused the take: said once, while it records on
        function onTakeErrorChanged() { if (takes.engine.takeError) { takes.failed = true; takes.say("The take can't be written: " + takes.engine.takeError, true) } }
        function onRecordBegun() { takes.begun = true }
        // The file couldn't be made: the engine says why (Studio shows it) and records nothing
        function onFailed(message) {
            if (!takes.recording || takes.begun) return
            takes.recording = false
            takes.ended()
            takes.cut()
        }
        function onArmAnswered(error) {
            takes.arming = Math.max(0, takes.arming - 1)
            if (!error) return
            if (takes.arming === 0) takes.armed = -1
            takes.say(error, true)
            takes.cut()
        }
        function onPeaks(m) {
            const w = Object.assign({}, takes.waves)
            w[takes.rel(m.path)] = m.error ? { every: 1, peaks: [], secs: 0, error: m.error } : m
            takes.waves = w
            takes.wavesRev++
        }
        // An engine started again (after a crash): its input armed anew, and a take it was recording kept, as far as
        // the file got (written whole every half second)
        function onStarted() {
            const e = takes.engine
            takes.arming = 0
            if (takes.busy && e.takePath && isFinite(e.takeStart) && e.takeSecs > 0)
                takes.add({ track: takes.armed, path: e.takePath, start: e.takeStart, len: e.takeSecs, dropped: 0 })
            takes.recording = false
            takes.ended()
            // (Studio sent the songs' folder with `inputs` before the song)
            if (takes.armed >= 0) takes.send()
        }
    }

    function rel(path) { return path.indexOf(folder + "/") === 0 ? path.slice(folder.length + 1) : path }
    // A file's waveform, asked of the engine the first time (wavesRev changes when it comes)
    function wave(file) {
        if (waves[file]) return waves[file]
        if (!asked[file]) {
            asked[file] = true
            Qt.callLater(() => takes.engine.send({ cmd: "peaks", path: file }))
        }
        return null
    }
    function forget(file) {
        delete asked[file]
        if (!(file in waves)) return
        const w = Object.assign({}, waves)
        delete w[file]
        waves = w
        wavesRev++
    }
}
