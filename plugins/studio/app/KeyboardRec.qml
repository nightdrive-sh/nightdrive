import QtQuick

// A control surface's Rec (a Komplete Kontrol A's, a Launchkey's Record, #5428): as in a DAW, Rec alone punches in and
// out while the song plays, and ⇧ Rec takes it again from the top after the count-in. The window's Record and r stay
// Studio.record (a count-in from a stop, at once while playing), which ⇧ Rec is from a stop.
// - punch: while the song plays, recording starts at once where the playhead is, and a second press ends it, the song
//   and the playhead going on either way: a take is often a few bars of a pass, and stopping to start it loses the
//   groove. From a stop it is Record; during a count-in, Record's stop. The audio take starts and ends with the MIDI.
// - again: while the song plays (recording or not), it stops and Record starts from the marker or the loop's start
//   after the count-in. That waits for the engine to say it has stopped: its `playing` going false after the count had
//   begun would end the count at once (Studio's Connections), and an audio take must be put down before the next.
QtObject {
    id: kr
    required property Item studio
    required property QtObject engine
    required property QtObject recorder
    required property QtObject takes

    // Why a take begun now would record nothing, or not the armed input ("": it would): said instead of a count-in and a
    // red Record over nothing (#5767). An audio track picked and not armed is refused though a keyboard's pads would
    // still reach the drum track: whether it has pads isn't known, and a sung take lost costs more than picking the drums
    readonly property bool keysHeard: engine.midiPorts.length > 0 && !studio.audioTrack
    readonly property string noTake: takes.canRecord ? ""
        : takes.armed >= 0 ? "The input is still opening: record again in a moment"
        : studio.audioTrack ? studio.track.name + " isn't armed: arm it to record onto it, or pick the track to play"
        : keysHeard ? ""
        : "Nothing to record from: no MIDI keyboard on the computer, and no audio track armed"
    // The audio take ended by itself (its track disarmed, another armed, the engine couldn't begin it): Record goes on
    // only for a keyboard, else it would stay red over nothing. The song plays on; a count-in ends
    function cut() {
        if (!recorder.on || keysHeard) return
        if (studio.counting) studio.stop()
        else recorder.stop()
    }

    // A take that would record nothing isn't begun, and why is said
    function refused() {
        if (studio.noTake === "") return false
        studio.say(studio.noTake, true)
        return true
    }

    function punch() {
        if (!engine.playing || studio.counting || studio.stopping) { studio.record(); return }
        if (recorder.on || takes.recording) {
            takes.stop()
            recorder.stop()
            return
        }
        punchIn()
    }
    // The notes at once; the audio once the take before is put down (out and in again before the engine has closed its
    // file, #5728): its `recorded`, coming late, would end the new take in the window while the engine recorded on
    function punchIn() {
        if (refused()) return
        recorder.start(-1)
        takes.finish(() => { if (recorder.on && engine.playing && !takes.recording) takes.start(engine.beat) })
    }

    property bool waiting: false             // stopped for Record, the count-in to begin once the engine has
    // Record pressed after Stop, before the engine has stopped (an iPad's presses may come together, #5728). Again
    // takes it back
    function afterStop() {
        if (waiting) { waiting = false; return }
        if (refused()) return
        waiting = true
        settle.restart()
    }
    function again() {
        if (waiting) return
        if (studio.counting) { studio.stop(); return }
        if (!engine.playing || studio.stopping) { studio.record(); return }
        if (refused()) return               // the song plays on
        studio.stop()                       // before waiting, which a Stop ends
        waiting = true
        settle.restart()
    }
    function begin() {
        if (!waiting) return
        waiting = false
        settle.stop()
        fromStop()
    }
    // A take still being put down first, so the next starts in a file of its own after it (AudioTakes.finish)
    function fromStop() {
        if (refused()) return
        takes.finish(() => { if (!kr.studio.counting && !kr.recorder.on) kr.studio.recordFromMarker() })
    }
    property Connections stopped: Connections {
        target: kr.engine
        function onPlayingChanged() { if (!kr.engine.playing) Qt.callLater(kr.begin) }
    }
    // An engine that never says so (gone meanwhile) doesn't leave ⇧ Rec waiting for good
    property Timer settle: Timer { interval: 1000; onTriggered: kr.begin() }
}
