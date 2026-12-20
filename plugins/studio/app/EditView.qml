import QtQuick
import qs
import "TrackColors.js" as TrackColors

// The pencil's roll, or an audio track's lane in its place (#5318), and the message line over either: the part of
// Studio's window under the sections. Its own file (#5355), out of Studio.qml, which gives it the song and the takes.
Item {
    id: view
    required property Item studio
    required property QtObject song
    required property QtObject takes         // audio tracks' recording (AudioTakes.qml, #5318)
    readonly property QtObject c: studio.look
    readonly property alias roll: roll
    readonly property alias lane: lane
    // The groups of the notes' own effects a paste brings along, by id (#5367, notefx.js settle): as the last paste
    // gave them on the track it was on, else the copied notes' on the track they came from; none on another
    function carry() {
        const c = roll.clipFrom, t = studio.track
        if (!c || !t) return null
        return c.pasted && c.pasted.track === t.id ? c.pasted.fx : c.track === t.id ? c.fx : null
    }

    PianoRoll {
        id: roll
        anchors.fill: parent
        visible: !view.studio.audioTrack
        c: view.studio.look
        track: view.studio.track
        // The other melodic tracks' notes, faint behind this one's: a melody drawn against the bass and chords
        ghosts: view.studio.track && view.studio.track.kind !== "drums"
                ? view.song.background("drums").map(t => ({ notes: t.notes, color: TrackColors.of(c.primary, t.id) })) : []
        noteColor: view.studio.track ? TrackColors.of(c.primary, view.studio.track.id) : c.primary
        live: view.studio.track ? view.studio.knobs.live.filter(n => n.track === view.studio.track.id) : []
        drumList: view.studio.engine.drumRows
        root: view.studio.project && view.studio.project.scale ? view.studio.project.scale.root : 0
        scale: view.studio.project && view.studio.project.scale ? view.studio.project.scale.mode : "chromatic"
        grid: view.studio.grid
        tool: view.studio.tool
        beats: view.song.beats
        beatsPerBar: view.studio.project ? view.studio.project.beatsPerBar : 4
        loopStart: view.studio.project ? view.studio.project.loopStart : 0
        loopEnd: view.studio.project ? view.studio.project.loopEnd : 0
        playBeat: view.studio.engine.playing ? Math.max(0, view.studio.engine.beat) : view.studio.marker
        playing: view.studio.engine.playing
        marker: view.studio.marker
        onCommit: notes => view.song.setNotes(view.song.picked, notes, true, view.carry())
        onCommitLinked: t => view.song.setLinked(view.song.picked, t, view.carry())
        fxOpen: view.studio.notesPage ? view.song.noteFx : 0
        onOpenFx: id => view.studio.openNoteFx(id)
        onGestureBegin: view.song.beginGesture()
        onGestureEnd: view.song.endGesture()
        onMessage: text => view.studio.say(text)
        onAudition: (key, vel, fx) => view.studio.audition(key, vel, fx)
        onPlayKey: key => view.studio.playKey(key, 100)
        onSeek: b => view.studio.seek(b)
        onMoveMarker: b => view.studio.marker = b
        onSetLoop: (s, e) => view.song.setSong({ loopStart: s, loopEnd: e })
    }

    // An audio track's clips and their waveforms, in the roll's place (#5318)
    AudioLane {
        id: lane
        anchors.fill: parent
        visible: view.studio.audioTrack
        c: view.studio.look
        takes: view.takes
        track: view.studio.audioTrack ? view.studio.track : null
        tempo: view.studio.project ? view.studio.project.tempo : 110
        tint: view.studio.track ? TrackColors.of(c.primary, view.studio.track.id) : c.primary
        // Every other track's notes, the drums' too: a take is sung or played against all of them
        ghosts: view.studio.audioTrack
                ? view.song.background("audio").map(t => ({ notes: t.notes || [], color: TrackColors.of(c.primary, t.id) })) : []
        grid: view.studio.grid
        beats: view.song.beats
        beatsPerBar: view.studio.project ? view.studio.project.beatsPerBar : 4
        loopStart: view.studio.project ? view.studio.project.loopStart : 0
        loopEnd: view.studio.project ? view.studio.project.loopEnd : 0
        playBeat: view.studio.engine.playing ? Math.max(0, view.studio.engine.beat) : view.studio.marker
        playing: view.studio.engine.playing
        marker: view.studio.marker
        armed: view.studio.track !== null && view.takes.armed === view.studio.track.id && view.studio.engine.armed === view.takes.armed
        inputPeak: armed ? view.studio.engine.inputPeak : 0
        onCommit: clips => view.song.setClips(view.song.picked, clips)
        onGestureBegin: view.song.beginGesture()
        onGestureEnd: view.song.endGesture()
        onTold: text => view.studio.say(text)
        onSeek: b => view.studio.seek(b)
        onSetLoop: (s, e) => view.song.setSong({ loopStart: s, loopEnd: e })
    }

    Text {
        visible: view.studio.message !== "" || view.studio.engine.mismatch || (view.studio.engine.ready && !view.studio.engine.audioOk)
        anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 12
        anchors.rightMargin: roll.cornerWidth - roll.cornerMargin + 12   // left of the zoom buttons (#5314)
        anchors.bottomMargin: roll.cornerMargin + 7                      // on their middle's line
        // Within the roll's grid (not over the key column), wrapped: the engine's errors can be long (ALSA's)
        width: Math.min(implicitWidth, parent.width - 24 - roll.cornerWidth - roll.keysW)
        wrapMode: Text.Wrap; horizontalAlignment: Text.AlignRight
        // A message passes; an engine of another protocol stays said until it is rebuilt (#5184)
        text: view.studio.message !== "" ? view.studio.message
            : view.studio.engine.mismatch ? "The sound engine is from another version: run nightstudio install to build it again"
            : "No sound output: " + view.studio.engine.audioError
        font.family: c.font; font.pixelSize: Theme.size.body
        color: view.studio.messageBad || view.studio.message === "" ? c.danger : c.accent
    }
}
