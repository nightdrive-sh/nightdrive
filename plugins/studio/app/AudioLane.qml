import QtQuick
import qs
import qs.kit
import "clips.js" as Clips
import "mix.js" as Mix

// An audio track's timeline (#5318), where the roll is for the others: its clips with their waveforms under the same bar
// numbers. A press on a clip picks it and a drag moves it on the grid (⇧: freely); an ⌥ click cuts it in two there,
// and b (Studio.qml) at the playhead or the marker. A click on the empty lane lets the clip go and puts the marker
// there. A clip moved or recorded over others cuts away what it covers of them (clips.js place). Each change one undo step (Song.setClips; clips.js does the arithmetic). Its own mouse, apart from the roll's.
// The strip at its left is the input's meter while the track is armed.
Item {
    id: lane
    required property QtObject c
    required property QtObject takes
    property var track: null
    property real tempo: 110
    property real grid: 0.25
    property real beats: 32
    property int beatsPerBar: 4
    property real loopStart: 0
    property real loopEnd: 0
    property real playBeat: 0
    property bool playing: false
    property real marker: 0
    property bool armed: false
    property real inputPeak: 0
    property color tint: c.primary
    property var ghosts: []                 // the other tracks' notes, faint behind the clips (ClipCanvas)
    property real zoom: 1
    readonly property real minZoom: 1
    readonly property real maxZoom: 64
    property int sel: -1                    // the picked clip's index
    signal commit(var clips)
    signal seek(real beat)
    signal setLoop(real start, real end)
    objectName: "audioLane"

    readonly property int gutterW: 56
    readonly property int rulerH: 24
    readonly property var clips: track && track.clips ? track.clips : []
    readonly property real fitPpb: Math.max(8, (flick.width - 12) / Math.max(1, beats))
    readonly property real ppb: fitPpb * zoom
    // A drag under way: the clips as they would be, shown until it is let go
    property var work: null
    readonly property var shown: work || clips
    readonly property int trackId: track ? track.id : -1
    onTrackIdChanged: sel = -1
    onClipsChanged: if (sel >= clips.length) sel = -1

    function snap(b, free) { return free ? Math.max(0, b) : Math.max(0, Math.round(b / grid) * grid) }

    RollRuler {
        x: lane.gutterW; width: parent.width - lane.gutterW; height: lane.rulerH
        c: lane.c
        ppb: lane.ppb; beats: lane.beats; beatsPerBar: lane.beatsPerBar; grid: lane.grid
        viewX: flick.contentX
        loopStart: lane.loopStart; loopEnd: lane.loopEnd
        playBeat: lane.playBeat
        onSeek: b => lane.seek(b)
        onSetLoop: (s, e) => lane.setLoop(s, e)
    }

    // The input's level while armed: a vertical meter, red at the top where it clips
    Item {
        y: lane.rulerH; width: lane.gutterW; height: parent.height - lane.rulerH
        Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.12) }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter; y: 10
            text: Icons.g("mic")
            font.family: Icons.family; font.pixelSize: 15
            color: lane.armed ? lane.c.danger : lane.c.faint
        }
        Rectangle {
            id: meterBg
            anchors.horizontalCenter: parent.horizontalCenter
            y: 36; width: 6; height: parent.height - 50; radius: 3
            color: Qt.rgba(1, 1, 1, 0.07)
            visible: lane.armed
            Rectangle {
                readonly property real level: Mix.meter(lane.inputPeak)
                anchors.bottom: parent.bottom
                width: parent.width; radius: 3
                height: parent.height * level
                color: level >= 0.999 ? lane.c.danger : level > 1 - 6 / Mix.FLOOR_DB ? lane.c.warning : lane.c.ok
                Behavior on height { NumberAnimation { duration: 90 } }
            }
        }
    }

    Flickable {
        id: flick
        x: lane.gutterW; y: lane.rulerH
        width: parent.width - lane.gutterW; height: parent.height - lane.rulerH
        contentWidth: Math.max(width, lane.beats * lane.ppb + 12)
        contentHeight: height
        clip: true
        interactive: false
        boundsBehavior: Flickable.StopAtBounds

        ClipCanvas {
            id: canvas
            x: flick.contentX
            width: flick.width; height: flick.height
            c: lane.c
            takes: lane.takes
            clips: lane.shown
            tempo: lane.tempo
            ppb: lane.ppb; beats: lane.beats; beatsPerBar: lane.beatsPerBar; grid: lane.grid
            loopStart: lane.loopStart; loopEnd: lane.loopEnd
            viewX: flick.contentX
            selected: lane.sel
            tint: lane.tint
            ghosts: lane.ghosts
            liveFrom: lane.takes.recording && lane.armed ? lane.takes.from : -1
            liveTo: lane.takes.recording && lane.armed ? lane.playBeat : -1
        }

        Rectangle {
            x: lane.playBeat * lane.ppb
            width: 2; height: flick.height
            color: lane.c.accent
            opacity: lane.playing ? 0.9 : 0.45
        }

        MouseArea {
            id: pen
            width: flick.contentWidth; height: flick.contentHeight
            hoverEnabled: true
            property int grabbed: -1
            property real grab: 0               // where in the clip it was taken, in beats
            property real pressX: 0
            property bool moved: false
            cursorShape: grabbed >= 0 && moved ? Qt.ClosedHandCursor
                       : Clips.at(lane.clips, mouseX / lane.ppb, lane.tempo) >= 0 ? Qt.OpenHandCursor : Qt.ArrowCursor
            onPressed: m => {
                const b = m.x / lane.ppb
                const i = Clips.at(lane.clips, b, lane.tempo)
                const free = (m.modifiers & Qt.ShiftModifier) !== 0
                if (i >= 0 && (m.modifiers & Qt.AltModifier)) {
                    lane.splitAt(i, lane.snap(b, free))
                    return
                }
                lane.sel = i
                grabbed = i
                moved = false
                pressX = m.x
                if (i >= 0) grab = b - lane.clips[i].start
                else lane.seek(Math.floor(b / lane.grid) * lane.grid)
            }
            onPositionChanged: m => {
                if (grabbed < 0 || !pressed) return
                if (!moved && Math.abs(m.x - pressX) < 4) return
                moved = true
                const free = (m.modifiers & Qt.ShiftModifier) !== 0
                lane.work = Clips.move(lane.clips, grabbed, lane.snap(m.x / lane.ppb - grab, free), lane.tempo)
            }
            onReleased: {
                if (grabbed >= 0 && moved && lane.work) {
                    // The moved clip stays picked: the only one of its file, offset and length
                    const o = lane.clips[grabbed]
                    const w = lane.work
                    lane.commit(w)
                    lane.sel = w.findIndex(c => c.file === o.file && c.offset === o.offset && c.len === o.len)
                }
                lane.work = null
                grabbed = -1
                moved = false
            }
            onWheel: w => lane.wheelAt(w.x, w.angleDelta, w.modifiers)
        }

        // The keys as caps, as the apps' hints have them (KeyCap): what arms the track, then what records
        KeyCap {
            visible: lane.clips.length === 0 && !lane.takes.recording
            x: flick.contentX + 24; y: 24
            c: lane.c
            keys: lane.armed ? "{Armed:}  r {records from the marker}  Space {stops}"
                             : "{No takes yet:}  a {arms the track}  r {records}"
        }
    }

    ZoomButtons {
        anchors.right: flick.right; anchors.bottom: flick.bottom; anchors.margins: 20
        z: 2
        c: lane.c
        roll: lane
        onWheel: (w, from) => { const p = from.mapToItem(pen, w.x, w.y); lane.wheelAt(p.x, w.angleDelta, w.modifiers) }
    }

    // ---- Editing, each one undo step

    function splitAt(i, b) {
        const next = Clips.split(clips, i, b, tempo)
        if (!next) return false
        commit(next)
        sel = next.findIndex(c => Math.abs(c.start - b) < 1e-9)
        return true
    }
    // b's: the picked clip if the beat is in it, else the clip under the beat
    function splitHere(b) {
        const i = sel >= 0 && b > clips[sel].start && b < Clips.end(clips[sel], tempo) ? sel : Clips.at(clips, b, tempo)
        return i >= 0 && splitAt(i, b)
    }
    function deleteSelected() {
        if (sel < 0 || sel >= clips.length) return false
        commit(Clips.remove(clips, sel))
        sel = -1
        return true
    }

    // ---- Zoom and scrolling, as the roll's
    function wheelAt(x, angleDelta, modifiers) {
        if (modifiers & Qt.ControlModifier) zoomAround(angleDelta.y > 0 ? 1 : -1, x, x - flick.contentX)
        else {
            const dx = (modifiers & Qt.ShiftModifier) || !angleDelta.x ? -angleDelta.y : -angleDelta.x
            flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, flick.contentX + dx))
        }
    }
    function zoomBy(dir) {
        const px = playBeat * ppb - flick.contentX
        const at = px >= 0 && px <= flick.width ? px : flick.width / 2
        zoomAround(dir, flick.contentX + at, at)
    }
    function zoomAround(dir, x, screenX) {
        const beatAt = x / ppb
        zoom = Math.max(minZoom, Math.min(maxZoom, zoom * (dir > 0 ? 1.25 : 0.8)))
        flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, beatAt * ppb - screenX))
    }

    Connections {
        target: lane
        function onPlayBeatChanged() {
            if (!lane.playing || lane.zoom <= 1) return
            const x = lane.playBeat * lane.ppb
            if (x < flick.contentX || x > flick.contentX + flick.width - 20)
                flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, x - 20))
        }
    }
}
