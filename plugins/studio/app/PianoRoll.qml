import QtQuick
import "music.js" as Music

// The pencil: where notes are drawn. A press on an empty cell makes a note (as long as the last one), dragging right
// makes it longer and up or down changes its pitch; a press on a note moves it, on its right end resizes it. On a drum
// track (or with Shift) a drag paints a hit on every cell it passes. The right button erases what it passes, and so
// does a double click. Every note heard as it is drawn. The changes are made on a copy and become the song's (one undo
// step) when the button is let go.
Item {
    id: roll
    required property QtObject c
    property var track: null
    property var ghosts: []             // the other tracks' notes and colours, [{ notes, color }…] (RollCanvas)
    property color noteColor: c.primary // this track's colour (TrackColors.js)
    property var drumList: []
    property int root: 9
    property string scale: "minor"
    property real grid: 0.25
    property real beats: 32
    property int beatsPerBar: 4
    property real loopStart: 0
    property real loopEnd: 0
    property real playBeat: 0
    property bool playing: false
    property real zoom: 1                   // 1: the whole song fits the width
    signal commit(var notes)
    signal audition(int key, int vel)
    signal seek(real beat)
    signal setLoop(real start, real end)

    readonly property bool drums: track !== null && track.kind === "drums"
    readonly property int keysW: drums ? 96 : 56
    readonly property int rulerH: 22
    readonly property var rows: drums ? Music.drumRows(drumList) : Music.melodicRows(root, scale, work)
    readonly property real rowH: drums ? Math.max(22, Math.min(34, (flick.height) / Math.max(1, rows.length)))
                                       : (scale === "chromatic" ? 14 : 20)
    readonly property real fitPpb: Math.max(8, (flick.width - 12) / Math.max(1, beats))
    readonly property real ppb: fitPpb * zoom
    readonly property real minLen: grid

    // The notes being worked on: the track's, or the copy a drag is changing
    property var work: track ? track.notes : []
    property int active: -1
    property real lastLen: 1
    onTrackChanged: if (mode === "") work = track ? track.notes : []
    // Scrolled to the notes only when another track is picked: an edit gives the same track anew, and the view
    // jumping under the pencil after each note would lose the place
    readonly property int trackId: track ? track.id : -1
    onTrackIdChanged: scrollToNotes()

    property string mode: ""                // draw, move, resize, paint, erase
    property real grab: 0                   // move: where in the note it was taken, in beats
    property int lastKey: -1

    function snapDown(b) { return Math.max(0, Math.floor(b / grid + 1e-6) * grid) }
    function snapNear(b) { return Math.max(0, Math.round(b / grid) * grid) }
    function rowAt(y) { return Math.max(0, Math.min(rows.length - 1, Math.floor(y / rowH))) }
    function keyAt(y) { return rows.length ? rows[rowAt(y)].key : 60 }
    function noteAt(x, y) {
        const key = keyAt(y), b = x / ppb
        for (let i = work.length - 1; i >= 0; i--) {
            const n = work[i]
            if (n.key === key && b >= n.t && b < n.t + Math.max(n.len, 4 / ppb)) return i
        }
        return -1
    }
    function hear(key) { if (key !== lastKey) { lastKey = key; roll.audition(key, 100) } }

    // Shows the track's notes when it is picked (the middle of them), or middle C's octave on an empty track
    function scrollToNotes() {
        if (!track || drums) { flick.contentY = 0; return }
        Qt.callLater(() => {
            let sum = 0
            for (const n of work) sum += n.key
            const key = work.length ? Math.round(sum / work.length) : 60
            let r = 0
            for (let i = 0; i < rows.length; i++) if (rows[i].key >= key) r = i
            flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, r * rowH - flick.height / 2))
        })
    }

    RollRuler {
        x: roll.keysW; width: parent.width - roll.keysW; height: roll.rulerH
        c: roll.c
        ppb: roll.ppb; beats: roll.beats; beatsPerBar: roll.beatsPerBar; grid: roll.grid
        viewX: flick.contentX
        loopStart: roll.loopStart; loopEnd: roll.loopEnd
        playBeat: roll.playBeat
        onSeek: b => roll.seek(b)
        onSetLoop: (s, e) => roll.setLoop(s, e)
    }

    RollKeys {
        y: roll.rulerH; width: roll.keysW; height: parent.height - roll.rulerH
        c: roll.c
        rows: roll.rows; rowH: roll.rowH; viewY: flick.contentY; drums: roll.drums
        onAudition: key => roll.audition(key, 100)
    }

    Flickable {
        id: flick
        x: roll.keysW; y: roll.rulerH
        width: parent.width - roll.keysW; height: parent.height - roll.rulerH
        contentWidth: Math.max(width, roll.beats * roll.ppb + 12)
        contentHeight: Math.max(height, roll.rows.length * roll.rowH)
        clip: true
        interactive: false                   // the mouse draws; the wheel scrolls (below)
        boundsBehavior: Flickable.StopAtBounds

        RollCanvas {
            id: canvas
            x: flick.contentX; y: flick.contentY
            width: flick.width; height: flick.height
            c: roll.c
            rows: roll.rows; rowH: roll.rowH; ppb: roll.ppb
            beats: roll.beats; beatsPerBar: roll.beatsPerBar; grid: roll.grid
            notes: roll.work; ghosts: roll.ghosts; noteColor: roll.noteColor; active: roll.active
            loopStart: roll.loopStart; loopEnd: roll.loopEnd
            viewX: flick.contentX; viewY: flick.contentY
            drums: roll.drums
        }

        Rectangle {
            id: playhead
            x: roll.playBeat * roll.ppb
            y: flick.contentY
            width: 2; height: flick.height
            color: roll.c.accent
            opacity: roll.playing ? 0.9 : 0.45
        }

        MouseArea {
            id: pen
            width: flick.contentWidth; height: flick.contentHeight
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            hoverEnabled: true
            cursorShape: roll.mode === "move" ? Qt.ClosedHandCursor
                       : roll.mode === "resize" || hoverEdge ? Qt.SizeHorCursor
                       : roll.mode === "erase" ? Qt.ForbiddenCursor : Qt.CrossCursor
            property bool hoverEdge: false
            property bool changed: false

            function edgeAt(x, y) {
                const i = roll.noteAt(x, y)
                if (i < 0 || roll.drums) return false
                const n = roll.work[i]
                return n.len * roll.ppb > 12 && x > (n.t + n.len) * roll.ppb - 7
            }
            function eraseAt(x, y) {
                const i = roll.noteAt(x, y)
                if (i < 0) return
                const w = roll.work.slice()
                w.splice(i, 1)
                roll.work = w
                changed = true
            }
            // A hit on the cell under the pointer, and on every cell of the row between it and the last one painted: a
            // fast drag skips cells between two mouse events, and a painted row should have no gaps
            property real lastPaint: -1
            property int lastPaintKey: -1
            function paintAt(x, y) {
                const t = roll.snapDown(x / roll.ppb), key = roll.keyAt(y)
                if (t >= roll.beats) return
                let from = t, to = t
                if (key === lastPaintKey && lastPaint >= 0) { from = Math.min(t, lastPaint); to = Math.max(t, lastPaint) }
                lastPaint = t
                lastPaintKey = key
                const len = roll.drums ? roll.grid : Math.min(roll.lastLen, roll.grid)
                const add = []
                for (let c = from; c <= to + 1e-6; c += roll.grid) {
                    if (!roll.work.some(n => n.key === key && Math.abs(n.t - c) < 1e-6))
                        add.push({ t: c, len: len, key: key, vel: 100 })
                }
                if (!add.length) return
                roll.work = roll.work.concat(add)
                roll.lastKey = -1
                roll.hear(key)
                changed = true
            }

            onPressed: m => {
                changed = false
                lastPaint = -1
                lastPaintKey = -1
                roll.lastKey = -1
                roll.work = roll.work.slice()
                if (m.button === Qt.RightButton) { roll.mode = "erase"; eraseAt(m.x, m.y); return }
                const hit = roll.noteAt(m.x, m.y)
                if (hit >= 0) {
                    roll.active = hit
                    const n = roll.work[hit]
                    roll.work[hit] = Object.assign({}, n)
                    if (edgeAt(m.x, m.y)) roll.mode = "resize"
                    else { roll.mode = "move"; roll.grab = m.x / roll.ppb - n.t; roll.hear(n.key) }
                } else if (roll.drums || (m.modifiers & Qt.ShiftModifier)) {
                    roll.mode = "paint"
                    paintAt(m.x, m.y)
                } else {
                    const t = roll.snapDown(m.x / roll.ppb)
                    if (t >= roll.beats) return
                    roll.mode = "draw"
                    roll.work.push({ t: t, len: Math.min(roll.lastLen, roll.beats - t), key: roll.keyAt(m.y), vel: 100 })
                    roll.active = roll.work.length - 1
                    roll.hear(roll.keyAt(m.y))
                    changed = true
                }
                canvas.requestPaint()
            }
            onPositionChanged: m => {
                if (roll.mode === "") { hoverEdge = edgeAt(m.x, m.y); return }
                const b = Math.max(0, m.x / roll.ppb)
                if (roll.mode === "erase") { eraseAt(m.x, m.y); canvas.requestPaint(); return }
                if (roll.mode === "paint") { paintAt(m.x, m.y); canvas.requestPaint(); return }
                const n = roll.work[roll.active]
                if (!n) return
                if (roll.mode === "draw") {
                    // Right makes it longer (to the cell under the pointer), up or down another note
                    const end = Math.ceil(b / roll.grid - 1e-6) * roll.grid
                    n.len = Math.max(roll.minLen, Math.min(roll.beats, end) - n.t)
                    n.key = roll.keyAt(m.y)
                    roll.hear(n.key)
                } else if (roll.mode === "move") {
                    n.t = Math.min(roll.beats - roll.grid, roll.snapNear(b - roll.grab))
                    n.key = roll.keyAt(m.y)
                    roll.hear(n.key)
                } else if (roll.mode === "resize") {
                    n.len = Math.max(roll.minLen, roll.snapNear(b) - n.t)
                }
                changed = true
                roll.work = roll.work.slice()
            }
            onReleased: {
                const n = roll.work[roll.active]
                if (n && (roll.mode === "draw" || roll.mode === "resize")) roll.lastLen = n.len
                if (changed) roll.commit(roll.work)
                roll.mode = ""
                roll.active = -1
            }
            onDoubleClicked: m => {
                if (m.button !== Qt.LeftButton) return
                // The first click of the two drew a note or took one: either way the note under the pointer goes
                eraseAt(m.x, m.y)
                roll.commit(roll.work)
                changed = false
            }
            onWheel: w => {
                if (w.modifiers & Qt.ControlModifier) {
                    // Zoom round the pointer, so what is under it stays there
                    const beatAt = w.x / roll.ppb, screenX = w.x - flick.contentX
                    roll.zoom = Math.max(1, Math.min(16, roll.zoom * (w.angleDelta.y > 0 ? 1.25 : 0.8)))
                    Qt.callLater(() => flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width,
                                                                              beatAt * roll.ppb - screenX)))
                } else {
                    const dx = (w.modifiers & Qt.ShiftModifier) ? -w.angleDelta.y : -w.angleDelta.x
                    const dy = (w.modifiers & Qt.ShiftModifier) ? 0 : -w.angleDelta.y
                    flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, flick.contentX + dx))
                    flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + dy * 0.5))
                }
            }
        }
    }

    // While playing, the view follows the playhead a page at a time
    Connections {
        target: roll
        function onPlayBeatChanged() {
            if (!roll.playing || roll.zoom <= 1) return
            const x = roll.playBeat * roll.ppb
            if (x < flick.contentX || x > flick.contentX + flick.width - 20)
                flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, x - 20))
        }
    }
}
