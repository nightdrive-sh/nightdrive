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

    function punch() {
        if (!engine.playing || studio.counting) { studio.record(); return }
        if (recorder.on || takes.recording) {
            takes.stop()
            recorder.stop()
            return
        }
        takes.start(engine.beat)
        recorder.start(-1)
    }

    property bool waiting: false             // stopped for ⇧ Rec, the count-in to begin once the engine has
    function again() {
        if (waiting) return
        if (studio.counting) { studio.stop(); return }
        if (!engine.playing) { studio.record(); return }
        waiting = true
        studio.stop()
        settle.restart()
    }
    function begin() {
        if (!waiting) return
        waiting = false
        settle.stop()
        // A take still being put down first, so the next starts in a file of its own after it (AudioTakes.finish)
        takes.finish(() => kr.studio.recordFromMarker())
    }
    property Connections stopped: Connections {
        target: kr.engine
        function onPlayingChanged() { if (!kr.engine.playing) Qt.callLater(kr.begin) }
    }
    // An engine that never says so (gone meanwhile) doesn't leave ⇧ Rec waiting for good
    property Timer settle: Timer { interval: 1000; onTriggered: kr.begin() }
}
