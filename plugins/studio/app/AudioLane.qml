import QtQuick
import qs
import "zoomfit.js" as ZoomFit
import qs.kit
import "clips.js" as Clips
import "mix.js" as Mix

// An audio track's timeline (#5318), where the roll is for the others: its clips with their waveforms under the same bar
// numbers. A press on a clip picks it and a drag moves it on the grid (⇧: freely); an ⌥ click cuts it in two there,
// and b (Studio.qml) at the playhead or the marker. A click on the empty lane lets the clip go and puts the marker
// there. A clip moved or recorded over others cuts away what it covers of them (clips.js place). Each change one undo step (Song.setClips; clips.js does the arithmetic). Its own mouse, apart from the roll's.
// A clip's gain (#5319) is the handle at its top right (ClipCanvas.chip): dragged up or down (⇧ finer) as one undo step
// (the drag a gesture), a double click puts it back to 0 dB; a right click opens its menu (ClipMenu.qml: Normalize).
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
    readonly property real maxZoom: Math.max(64, beats / Math.max(1, beatsPerBar))
    property int sel: -1                    // the picked clip's index
    signal commit(var clips)
    signal seek(real beat)
    signal setLoop(real start, real end)
    signal gestureBegin()                   // a gain drag's changes make one undo step (Song.beginGesture)
    signal gestureEnd()
    signal told(string text)                // a line for the window's message (Studio.say)
    objectName: "audioLane"

    readonly property int gutterW: 56
    readonly property int rulerH: 24
    readonly property var clips: track && track.clips ? track.clips : []
    readonly property real fitPpb: Math.max(8, (flick.width - 12) / Math.max(1, beats))
    readonly property real ppb: fitPpb * zoom
    readonly property real viewX: flick.contentX   // the view's scroll, for the sections over it (SectionStrip)
    // A drag under way: the clips as they would be, shown until it is let go
    property var work: null
    readonly property var shown: work || clips
    readonly property int trackId: track ? track.id : -1
    // Another track: a gain drag under way ends (its gesture closed) and the clip's menu closes, so neither acts on
    // this track's clip of the same index
    onTrackIdChanged: { sel = -1; pen.endGain(); clipMenu.close() }
    onClipsChanged: if (sel >= clips.length) sel = -1

    function snap(b, free) { return free ? Math.max(0, b) : Math.max(0, Math.round(b / grid) * grid) }

    // The playhead drawn between the engine's pos events, at the screen's rate (#5324)
    SmoothBeat { id: shownBeat; beat: lane.playBeat; playing: lane.playing; active: lane.visible }

    RollRuler {
        x: lane.gutterW; width: parent.width - lane.gutterW; height: lane.rulerH
        c: lane.c
        ppb: lane.ppb; beats: lane.beats; beatsPerBar: lane.beatsPerBar; grid: lane.grid
        viewX: flick.contentX
        loopStart: lane.loopStart; loopEnd: lane.loopEnd
        playBeat: shownBeat.value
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
            // Not during a count-in (#5378), where the playhead is still before the take's start
            readonly property bool live: lane.takes.recording && lane.armed && lane.playBeat >= lane.takes.from
            liveFrom: live ? lane.takes.from : -1
            liveTo: live ? lane.playBeat : -1
        }

        Rectangle {
            x: shownBeat.value * lane.ppb
            width: 2; height: flick.height
            color: lane.c.accent
            opacity: lane.playing ? 0.9 : 0.45
        }

        MouseArea {
            id: pen
            width: flick.contentWidth; height: flick.contentHeight
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            property int grabbed: -1
            property real grab: 0               // where in the clip it was taken, in beats
            property real pressX: 0
            property bool moved: false
            // A gain handle being dragged: its clip, its gain when taken, where; the gesture begun once it moves, so
            // a click or a double click on it makes no undo step of its own
            property int gainClip: -1
            property var gainKey: null          // which clip that is (clipKey): found again on each step, by place
            property real gainFrom: 0
            property real pressY: 0
            property bool gesture: false
            readonly property int chipUnder: containsMouse ? canvas.chipAt(mouseX, mouseY) : -1
            cursorShape: gainClip >= 0 || chipUnder >= 0 ? Qt.SizeVerCursor
                       : grabbed >= 0 && moved ? Qt.ClosedHandCursor
                       : Clips.at(lane.clips, mouseX / lane.ppb, lane.tempo) >= 0 ? Qt.OpenHandCursor : Qt.ArrowCursor
            onPositionChanged: m => {
                if (!pressed) { canvas.hovered = Clips.at(lane.clips, m.x / lane.ppb, lane.tempo); return }
                if (gainClip >= 0) {
                    if (!gesture && Math.abs(m.y - pressY) < 2) return
                    if (!gesture) { gesture = true; lane.gestureBegin() }
                    // 0.2 dB a pixel, ⇧ a quarter of that: 6 dB in 30 px, a tenth of a dB still within reach
                    const per = (m.modifiers & Qt.ShiftModifier) ? 0.05 : 0.2
                    // The clips may have changed under the drag (a take landing): the same clip, or the drag ends
                    gainClip = lane.indexOf(gainKey)
                    if (gainClip < 0) { endGain(); return }
                    lane.setGain(gainClip, gainFrom + (pressY - m.y) * per)
                    return
                }
                if (grabbed < 0) return
                if (!moved && Math.abs(m.x - pressX) < 4) return
                moved = true
                const free = (m.modifiers & Qt.ShiftModifier) !== 0
                lane.work = Clips.move(lane.clips, grabbed, lane.snap(m.x / lane.ppb - grab, free), lane.tempo)
            }
            onExited: if (!pressed) canvas.hovered = -1
            onPressed: m => {
                const b = m.x / lane.ppb
                const i = Clips.at(lane.clips, b, lane.tempo)
                if (m.button === Qt.RightButton) {
                    if (i < 0) return
                    lane.sel = i
                    clipMenu.openAt(pen, Qt.point(m.x, m.y), i)
                    return
                }
                const free = (m.modifiers & Qt.ShiftModifier) !== 0
                const chip = canvas.chipAt(m.x, m.y)
                if (chip >= 0) {
                    lane.sel = chip
                    gainClip = chip
                    gainKey = lane.clipKey(lane.clips[chip])
                    gainFrom = Clips.gainOf(lane.clips[chip])
                    pressY = m.y
                    canvas.chipHot = true
                    return
                }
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
            onDoubleClicked: m => {
                const chip = canvas.chipAt(m.x, m.y)
                if (chip >= 0 && Clips.gainOf(lane.clips[chip]) !== 0) lane.setGain(chip, 0)
            }
            onReleased: {
                if (gainClip >= 0) {
                    endGain()
                    return
                }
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
            function endGain() {
                if (gesture) lane.gestureEnd()
                gesture = false
                gainClip = -1
                gainKey = null
                canvas.chipHot = chipUnder >= 0
            }
            onCanceled: {
                endGain()
                lane.work = null
                grabbed = -1
                moved = false
            }
            onChipUnderChanged: if (gainClip < 0) canvas.chipHot = chipUnder >= 0
            onWheel: w => lane.wheelAt(w.x, w.angleDelta, w.modifiers)
        }

        // The handle's tip: what it does, once the pointer rests on it
        Tip {
            readonly property var r: pen.chipUnder >= 0 ? canvas.chip(pen.chipUnder) : null
            x: r ? r.x + r.w - width : 0
            y: r ? r.y + r.h + 6 : 0
            c: lane.c
            text: "Clip gain: drag up or down (⇧ finer), double-click for 0 dB"
            hovered: r !== null && pen.gainClip < 0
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

    ClipMenu {
        id: clipMenu
        c: lane.c
        lane: lane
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
    // Clip i's gain (#5319): a drag's step or the menu's, one undo step unless a gesture holds them together
    function setGain(i, db) {
        if (i < 0 || i >= clips.length) return
        const next = Clips.setGain(clips, i, db)
        if (Clips.gainOf(next[i]) !== Clips.gainOf(clips[i])) commit(next)
    }
    // A clip by its place (file, where in it, where on the lane), which a gain change keeps: what a drag or the menu
    // holds on to rather than an index, which a take landing or an undo can give to another clip
    function clipKey(c) { return c ? { file: c.file, offset: c.offset, start: c.start } : null }
    function indexOf(k) { return k ? clips.findIndex(c => c.file === k.file && c.offset === k.offset && c.start === k.start) : -1 }

    // Its loudest sample to −1 dBFS, from its waveform
    function normalize(i) {
        const cl = clips[i]
        if (!cl) return
        const wave = takes.wave(cl.file)
        if (wave && wave.error) { told("Can't read the clip's file: " + wave.error); return }
        const peak = Clips.peakOf(cl, wave)
        const g = Clips.normalizeGain(peak)
        if (g === null) told(peak === 0 ? "The clip is silent" : "Its waveform hasn't come yet: try again in a moment")
        else setGain(i, g)
    }
    // Clip i's menu at its middle, as a right click opens it there (shell.qml's clipMenu, for checks)
    function openMenu(i) {
        const c = clips[i]
        if (!c) return
        sel = i
        clipMenu.openAt(pen, Qt.point((c.start + (Clips.end(c, tempo) - c.start) / 2) * ppb, flick.height / 2), i)
    }
    // The menu's Split at Marker: at the playhead while playing, else the marker, as b
    function splitMarker(i) {
        const c = clips[i]
        if (!c || playBeat <= c.start || playBeat >= Clips.end(c, tempo) || !splitAt(i, playBeat))
            told("The marker isn't inside this clip")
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
    // The beat in sight, the view moved only as far as it must (← → moving the marker, #5354)
    function reveal(beat) {
        const x = beat * ppb, margin = 40
        let to = flick.contentX
        if (x < to + margin) to = x - margin
        else if (x > to + flick.width - margin) to = x - flick.width + margin
        flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, to))
    }
    // Where the view is, and back there (StudioKeep), as the roll's
    function place() { return { zoom: zoom, beat: flick.contentX / ppb } }
    function resume(p) {
        zoom = Math.max(minZoom, Math.min(maxZoom, p.zoom || 1))
        Qt.callLater(() => { flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, (p.beat || 0) * ppb)) })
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
    // As the roll's (#5380): 4 whole bars fill the view
    function fitBars() {
        const f = ZoomFit.fit(flick.width, fitPpb, ppb, flick.contentX, beats, beatsPerBar, playBeat, minZoom, maxZoom, 4, 12)
        zoom = f.zoom
        flick.contentX = f.x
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
