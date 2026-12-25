import QtQuick
import "music.js" as Music
import "select.js" as Select
import "regions.js" as Regions
import "notefx.js" as NoteFx
import "groove.js" as Groove
import "zoomfit.js" as ZoomFit

// The pencil: where notes are drawn, a track's notes on a grid of rows (keys or a kit's pieces) and beats. The mouse is
// RollPen.qml's (drawing, the box, moving, repeating); the keys (Studio.qml) move, delete, copy and duplicate the
// selected notes through the functions at the end, each one undo step (select.js does the arithmetic). ⌘V pastes a copy
// linked to the notes copied, ⌘⌥V one of their own (#5323, RollRegions.qml).
Item {
    id: roll
    required property QtObject c
    property var track: null
    property var live: []               // the notes being recorded on this track (Recorder.live, LiveNotes)
    property var ghosts: []             // the other tracks' notes and colours, [{ notes, color }…] (RollCanvas)
    property color noteColor: c.primary // this track's colour (TrackColors.js)
    property var drumList: []
    property int root: 9
    property string scale: "minor"
    property real grid: 0.25
    property string tool: "draw"            // draw or select (RollPen, #5381)
    property real beats: 32
    property int beatsPerBar: 4
    property real loopStart: 0
    property real loopEnd: 0
    property real playBeat: 0
    property bool playing: false
    property real zoom: 1                   // 1: the whole song fits the width
    // The zoom buttons' room from the grid's edges (Jari: clear of them, not tight in the corner), and what they take
    // of the bottom-right, the room included
    readonly property int cornerMargin: 20
    readonly property int cornerWidth: zoomButtons.width + 2 * cornerMargin
    readonly property real minZoom: 1
    // Room for a bar to fill the view in a long song (the 4 bars' fit, #5380), and never less than before
    readonly property real maxZoom: Math.max(16, beats / Math.max(1, beatsPerBar))
    property real marker: 0                 // where ⌘V pastes
    property var sel: []                    // the selected notes: indices into work, sorted (select.js)
    property var clip: []                   // what ⌘C copied, from beat 0 (select.js copy): kept across tracks
    property var clipFrom: null             // where it came from, for a linked paste (regions.js pasteLinked)
    readonly property var spans: Regions.spans(track)   // the linked copies' regions, drawn and given tabs
    signal commit(var notes)
    signal openFx(int id)                   // a note's effect tile clicked: its group's tab (NoteFxTiles, #5367)
    property int fxOpen: 0                  // the group whose tab is open, its notes outlined
    signal commitLinked(var track)          // the track's notes, patterns and regions at once (RollRegions)
    signal message(string text)             // a word for the window's message line (a linked paste that can't go there)
    signal audition(int key, int vel, int fx)   // fx: the note's own effect, heard with it (#5373)
    signal playKey(int key)
    signal gestureBegin()                   // a wheel's turn of velocities is one undo step (VelocityWheel, Song.beginGesture)
    signal gestureEnd()
    signal seek(real beat)
    signal moveMarker(real beat)            // the marker after a paste (RollRegions.markerAfter, #5421)
    signal setLoop(real start, real end)

    readonly property bool drums: track !== null && track.kind === "drums"
    readonly property int keysW: drums ? 96 : 56
    readonly property int rulerH: 24
    readonly property var rows: drums ? Music.drumRows(drumList) : Music.melodicRows(root, scale, work)
    readonly property real rowH: drums ? Math.max(22, Math.min(34, (flick.height) / Math.max(1, rows.length)))
                                       : (scale === "chromatic" ? 14 : 20)
    readonly property real fitPpb: Math.max(8, (flick.width - 12) / Math.max(1, beats))
    readonly property real ppb: fitPpb * zoom
    readonly property real viewX: flick.contentX   // the view's scroll, for the sections over it (SectionStrip)
    readonly property real viewY: flick.contentY
    readonly property var velocity: velWheel        // the wheel's velocity turns, for checks (VelocityWheel.test)
    readonly property real minLen: grid

    // The notes being worked on: the track's, or the copy a drag is changing
    property var work: track ? track.notes : []
    property int active: -1
    property real lastLen: 1
    // The selection is indices into work: notes that aren't the ones it was made on (an undo, a recording) let it go,
    // while the roll's own commit, which comes back with the selected notes where they were (a linked copy's others
    // changed with them, regions.js fold), keeps it
    onTrackChanged: if (mode === "") {
        const next = track ? track.notes : []
        if (sel.length && !sel.every(i => same(next[i], work[i]))) sel = []
        work = next
    }
    function same(a, b) { return !!a && !!b && a.t === b.t && a.len === b.len && a.key === b.key && a.vel === b.vel }
    // Scrolled to the notes only when another track is picked: an edit gives the same track anew, and the view
    // jumping under the pencil after each note would lose the place
    readonly property int trackId: track ? track.id : -1
    onTrackIdChanged: { sel = []; scrollToNotes() }

    property string mode: ""                // the mouse at work (RollPen): draw, move, resize, paint, repeat, erase, box, moveSel
    readonly property alias pen: pen        // its gestures, for checks (RollTests)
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
    function hear(key, fx) { if (key !== lastKey) { lastKey = key; roll.audition(key, 100, fx || 0) } }

    // Shows the track's notes when it is picked (the middle of them), or middle C's octave on an empty track
    function scrollToNotes() {
        if (!track || drums) { flick.contentY = 0; return }
        Qt.callLater(() => {
            if (resumeAt) return putView()
            let sum = 0
            for (const n of work) sum += n.key
            const key = work.length ? Math.round(sum / work.length) : 60
            let r = 0
            for (let i = 0; i < rows.length; i++) if (rows[i].key >= key) r = i
            flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, r * rowH - flick.height / 2))
        })
    }

    // The playhead drawn between the engine's pos events, at the screen's rate (#5324)
    SmoothBeat { id: shownBeat; beat: roll.playBeat; playing: roll.playing; active: roll.visible }

    RollRuler {
        x: roll.keysW; width: parent.width - roll.keysW; height: roll.rulerH
        c: roll.c
        ppb: roll.ppb; beats: roll.beats; beatsPerBar: roll.beatsPerBar; grid: roll.grid
        viewX: flick.contentX
        loopStart: roll.loopStart; loopEnd: roll.loopEnd
        playBeat: shownBeat.value
        onSeek: b => roll.seek(b)
        onSetLoop: (s, e) => roll.setLoop(s, e)
    }

    RollKeys {
        y: roll.rulerH; width: roll.keysW; height: parent.height - roll.rulerH
        c: roll.c
        rows: roll.rows; rowH: roll.rowH; viewY: flick.contentY; drums: roll.drums
        onAudition: key => roll.playKey(key)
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
            regions: roll.spans; colorOf: regionTabs.colorOf; bandOf: regionTabs.bandOf
            selected: roll.sel
            loopStart: roll.loopStart; loopEnd: roll.loopEnd
            viewX: flick.contentX; viewY: flick.contentY
            drums: roll.drums
        }

        // The notes being recorded, growing with the playhead until let go (#5379)
        LiveNotes {
            notes: roll.live; canvas: canvas; beat: shownBeat.value; grid: roll.grid; color: roll.noteColor
            end: roll.loopEnd > roll.loopStart ? roll.loopEnd : roll.beats
        }

        Rectangle {
            id: playhead
            x: shownBeat.value * roll.ppb
            y: flick.contentY
            width: 2; height: flick.height
            color: roll.c.accent
            opacity: roll.playing ? 0.9 : 0.45
        }

        // The mouse: drawing, the box, moving and repeating (RollPen.qml)
        RollPen {
            id: pen
            width: flick.contentWidth; height: flick.contentHeight
            roll: roll
            canvas: canvas
        }

        VelocityWheel { id: velWheel; roll: roll; z: 1 }
        // The notes' own effects' tiles, over the pencil so a click on one is the tile's (#5367)
        NoteFxTiles { roll: roll; open: roll.fxOpen; onPicked: id => { if (roll.mode === "") { roll.sel = NoteFx.notesOf(roll.work, id); roll.openFx(id) } } }

        // The linked copies' tabs, over the pencil so a click on one is the tab's
        RollRegions {
            id: regionTabs
            width: flick.contentWidth; height: flick.contentHeight
            c: roll.c
            roll: roll
            viewY: flick.contentY
        }
    }

    // The − + over the grid's corner (#5314): over the flick, not in it, so they stay put as it scrolls; clear of the
    // edges, where nothing scrolls by a bar either
    ZoomButtons {
        id: zoomButtons
        anchors.right: flick.right; anchors.bottom: flick.bottom; anchors.margins: roll.cornerMargin
        z: 2                                // over the window's message line (Studio), which keeps left of them
        c: roll.c
        roll: roll
        // The wheel over them works as over the grid, at the pointer's place in it
        onWheel: (w, from) => {
            const p = from.mapToItem(pen, w.x, w.y)
            roll.wheelAt(p.x, p.y, w.angleDelta, w.modifiers)
        }
    }

    // ---- Zoom. The wheel, at (x, y) in the roll's content: with Ctrl it zooms round the pointer, so what is under it
    // stays there; else it scrolls (with Shift sideways)
    function wheelAt(x, y, angleDelta, modifiers) {
        if (modifiers & Qt.ControlModifier) {
            zoomAround(angleDelta.y > 0 ? 1 : -1, x, x - flick.contentX)
        } else {
            const dx = (modifiers & Qt.ShiftModifier) ? -angleDelta.y : -angleDelta.x
            const dy = (modifiers & Qt.ShiftModifier) ? 0 : -angleDelta.y
            flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, flick.contentX + dx))
            flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, flick.contentY + dy * 0.5))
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
    // A step in (dir 1) or out (-1), the + − keys' and buttons': round the playhead while it is in sight, else round
    // the view's centre, so what one looks at stays where it was
    function zoomBy(dir) {
        const px = playBeat * ppb - flick.contentX
        const at = px >= 0 && px <= flick.width ? px : flick.width / 2
        zoomAround(dir, flick.contentX + at, at)
    }
    // The beat at content x stays at screenX in the view
    function zoomAround(dir, x, screenX) {
        const beatAt = x / ppb
        zoom = Math.max(minZoom, Math.min(maxZoom, zoom * (dir > 0 ? 1.25 : 0.8)))
        // At once, not later: contentWidth follows the zoom by its binding, and a second step before a deferred one
        // would read the old contentX with the new ppb and drift (review)
        flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, beatAt * ppb - screenX))
    }
    // The middle zoom button and 0 (#5380): 4 whole bars fill the view, from the playhead's bar (or the left edge's)
    function fitBars() {
        const f = ZoomFit.fit(flick.width, fitPpb, ppb, flick.contentX, beats, beatsPerBar, playBeat, minZoom, maxZoom, 4, 12)
        zoom = f.zoom
        flick.contentX = f.x
    }
    // For checks: the grid's width in pixels and where the view is
    // Where the view is, in beats and rows, and back there (StudioKeep): a window of another width has the same bar at its
    // left. Held a moment, as the song's opening shows the track's notes and the window takes its size meanwhile
    property var resumeAt: null
    function place() { return resumeAt || { zoom: zoom, beat: flick.contentX / ppb, row: flick.contentY / rowH } }
    function resume(p) {
        resumeAt = p
        zoom = Math.max(minZoom, Math.min(maxZoom, p.zoom || 1))
        putView()
        resumed.restart()
    }
    function putView() {
        flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, (resumeAt.beat || 0) * ppb))
        flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, (resumeAt.row || 0) * rowH))
    }
    Timer { id: resumed; interval: 500; onTriggered: { roll.putView(); roll.resumeAt = null } }
    function zoomState() { return { zoom: zoom, width: flick.contentWidth, viewX: flick.contentX, view: flick.width, ppb: ppb } }

    // ---- The selection, the keys' edits (Studio.qml) and the functions IPC calls for checks and pictures

    function selectAll() { if (mode === "") sel = Select.all(work) }
    // The notes that start in [t0, t1): a section's, picked over the roll (#5329)
    function selectRange(t0, t1) { if (mode === "") sel = work.map((n, i) => n.t >= t0 - 1e-6 && n.t < t1 - 1e-6 ? i : -1).filter(i => i >= 0) }
    function clearSelection() { if (mode === "") sel = [] }

    // A key's edit, one undo step. Not while the mouse is at work: a drag rebuilds the notes from where it began, and
    // would put back what the key changed.
    function edit(w, s) {
        if (!w || mode !== "") return false
        work = w
        sel = s === undefined ? sel : s
        commit(work)
        return true
    }
    // ← →: a grid step
    function nudge(dir) { edit(Select.shift(work, sel, dir * grid, null, beats)) }
    // ↑ ↓: a step in the scale (on drums, the next row), or with ⇧ an octave
    function transpose(dir, octave) {
        let keyOf
        if (drums) {
            if (octave) return
            keyOf = k => {
                const at = rows.findIndex(r => r.key === k)
                return at >= 0 && at - dir >= 0 && at - dir < rows.length ? rows[at - dir].key : null
            }
        } else if (octave) {
            keyOf = k => k + 12 * dir >= Music.LOWEST && k + 12 * dir <= Music.HIGHEST ? k + 12 * dir : null
        } else {
            const steps = Music.scaleOf(scale).steps
            keyOf = k => Select.stepKey(k, dir, root, steps, Music.LOWEST, Music.HIGHEST)
        }
        if (edit(Select.shift(work, sel, 0, keyOf, beats))) { lastKey = -1; hear(work[sel[0]].key, work[sel[0]].fx) }
    }
    // An ⌥ click's chord at beat t on key (the root), as long as the last note drawn: one undo step, the chord the
    // selection (whatever was selected let go). A note already in its place is replaced, not doubled (Select.paste).
    // The root's index, for the drag that may follow; -1 when nothing was drawn.
    function drawChord(t, key) {
        if (drums || t >= beats) return -1
        const keys = Music.chord(key, root, Music.scaleOf(scale).steps, Music.HIGHEST)
        const len = Math.min(lastLen, beats - t)
        const r = Select.paste(work, keys.map(k => ({ t: 0, len: len, key: k, vel: 100 })), t, beats)
        sel = []
        if (!edit(r.notes, r.sel)) return -1
        // The root is heard as the drag begins (moveBegin), the others here
        for (let j = 1; j < keys.length; j++) audition(keys[j], 100, 0)
        return r.sel[0]
    }
    function deleteSelected() { if (sel.length) edit(Select.remove(work, sel), []) }
    function copySelected() {
        if (!sel.length) return
        clip = Select.copy(work, sel)
        clipFrom = { track: track.id, src: Regions.source(work, sel), link: null,
                     fx: NoteFx.used(track, work, sel) }   // the notes' effects go with them (#5367)
    }
    function paste() { if (clip.length) regionTabs.paste() }
    function pastePlain() { regionTabs.pastePlain() }
    function unlinkSelected() { return regionTabs.unlinkSelected() }
    function regionMenu(n) { return regionTabs.testMenu(n) }
    function duplicateSelected() {
        if (!sel.length) return
        const r = Select.duplicate(work, sel, grid, beats)
        if (r.sel.length) edit(r.notes, r.sel)
    }
    // q (#5371): the selected notes (none: the track's) half way to the grid; q again right after, onto it. The second
    // press is known by the notes being as the first left them: an edit, an undo or another grid in between starts
    // over at half. "half", "full", or "" when every note is on the grid already. One undo step each.
    property string quantized: ""
    function quantize() {
        const idx = sel.length ? sel : Select.all(work)
        const mark = JSON.stringify([trackId, grid, idx, work])
        const full = quantized === mark
        if (!edit(Groove.quantize(work, idx, grid, full ? 1 : 0.5, beats, spans))) { quantized = ""; return "" }
        quantized = full ? "" : JSON.stringify([trackId, grid, idx, work])
        return full ? "full" : "half"
    }
    // ⇧Q: small random errors in the same notes' starts and velocities, as played (Groove.HUMAN_MS, HUMAN_VEL); spb is
    // the song's seconds a beat. Each press one undo step, on top of the last. The number of notes changed. A linked
    // copy's note changes alike in every copy (groove.js), as any edit of it does.
    function humanize(spb) {
        const idx = sel.length ? sel : Select.all(work)
        if (!idx.length || !edit(Groove.humanize(work, idx, Groove.HUMAN_MS, Groove.HUMAN_VEL, spb, beats, spans))) return 0
        quantized = ""
        return idx.length
    }

    // A key's row's middle in the content, for checks over IPC (RollTests.qml) and the velocity wheel's tip
    readonly property RollTests tests: RollTests { roll: roll }
    function yOf(key) { return Math.max(0, rows.findIndex(r => r.key === key)) * rowH + rowH / 2 }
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
