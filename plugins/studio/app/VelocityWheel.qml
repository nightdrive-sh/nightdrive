import QtQuick
import qs
import "select.js" as Select

// The wheel over a note sets its velocity (#5366): a notch up or down is 4 (⇧ 1), over a selected note every selected
// note's by the same amount (select.js addVel), with a "vel 96" tip over the note while it turns. A turn is a burst of
// wheel events with less than `idle` between them: it is one undo step (Song's gesture), and once it stops the note is
// heard at its new velocity.
//
// What a burst does is settled by its first event, so the roll's own scroll isn't taken over: a scroll begun off a
// note goes on scrolling when the notes slide under the pointer, and a turn begun on a note stays on that note. A
// sideways swipe, Ctrl (zoom) and a burst begun on the empty grid are the roll's (PianoRoll.wheelAt).
//
// Lives in the roll's Flickable, so its tip is in the content's coordinates as the pen's events are.
Item {
    id: vw
    required property var roll
    readonly property int step: 4
    readonly property int fineStep: 1
    readonly property int idle: 450          // ms between notches that still make one turn

    property string burst: ""                // "", "vel" or "scroll": what this burst does
    property var targets: []                 // the notes it turns: indices into roll.work
    property int pointed: -1                 // the one under the pointer when it began, the tip's and the sound's
    property real acc: 0                     // a touchpad's small deltas, gathered to a notch (120)
    property var mine: []                    // the notes as the turn last left them
    readonly property bool turning: burst === "vel"

    // A wheel event at (x, y) in the content: true when it turned velocities, false when the roll should scroll
    function turn(x, y, angleDelta, modifiers) {
        if (modifiers & Qt.ControlModifier) { finish(); return false }
        const shift = (modifiers & Qt.ShiftModifier) !== 0
        // ⇧ turns a wheel's y into x on some systems (as Knob.qml reads it)
        const d = angleDelta.y || (shift ? angleDelta.x : 0)
        if (burst === "") {
            const i = d && roll.mode === "" ? roll.noteAt(x, y) : -1
            burst = i >= 0 ? "vel" : "scroll"
            if (i >= 0) {
                pointed = i
                targets = roll.sel.indexOf(i) >= 0 ? roll.sel.slice() : [i]
                acc = 0
                mine = roll.work
                roll.gestureBegin()
            }
        }
        quiet.restart()
        if (burst !== "vel") return false
        // A sideways swipe mid-turn is still the roll's scroll
        if (!d) return angleDelta.x === 0
        acc += d
        const notches = acc > 0 ? Math.floor(acc / 120) : Math.ceil(acc / 120)
        if (!notches) return true
        acc -= notches * 120
        mine = Select.addVel(roll.work, targets, notches * (shift ? fineStep : step))
        roll.work = mine
        roll.commit(roll.work)
        return true
    }

    // The turn ends: one undo step closed, the note heard as it now is (not when cut off by another change: its notes
    // are no longer the ones it turned)
    function finish(silent) {
        quiet.stop()
        if (burst === "vel") {
            roll.gestureEnd()
            const n = silent ? null : roll.work[pointed]
            if (n) roll.audition(n.key, n.vel, n.fx || 0)
        }
        burst = ""
        mine = []
        targets = []
        pointed = -1
        acc = 0
    }

    // For checks and pictures (a test window gets no mouse): n notches (- down) over the note at (t, key), ⇧ held or
    // not, as one turn; hold leaves it open, its tip shown, until the next. False when it would have scrolled
    function test(t, key, n, shift, hold) {
        finish()
        const r = turn(t * roll.ppb + 1, roll.yOf(key), Qt.point(0, 120 * n), shift ? Qt.ShiftModifier : Qt.NoModifier)
        if (hold) quiet.stop()
        else finish()
        return r
    }

    Timer { id: quiet; interval: vw.idle; onTriggered: vw.finish() }

    // Anything else mid-turn ends it at once, before that change is committed: another track picked, a click or drag
    // begun, a key's edit, an undo. Its targets are indices into the notes it began on, and an edit made while Song's
    // gesture is open would join the turn's undo step (review). Its own commit comes back as equal notes (regions.js fold).
    Connections {
        target: vw.roll
        enabled: vw.turning
        function onTrackIdChanged() { vw.finish(true) }
        function onModeChanged() { if (vw.roll.mode !== "") vw.finish(true) }
        function onWorkChanged() {
            const w = vw.roll.work, m = vw.mine
            if (w !== m && (w.length !== m.length || w.some((n, i) => !vw.roll.same(n, m[i])))) vw.finish(true)
        }
    }

    // The tip, over the note's start (under it on the top row), kept in the view
    readonly property var note: turning && pointed >= 0 && pointed < roll.work.length ? roll.work[pointed] : null
    Rectangle {
        id: tip
        objectName: "velocityTip"
        visible: vw.note !== null
        readonly property real rowTop: vw.note ? roll.yOf(vw.note.key) - roll.rowH / 2 : 0
        x: vw.note ? Math.max(roll.viewX + 2, vw.note.t * roll.ppb) : 0
        y: rowTop - height - 3 < roll.viewY ? rowTop + roll.rowH + 3 : rowTop - height - 3
        width: label.implicitWidth + 12; height: label.implicitHeight + 6
        radius: 4
        color: roll.c.raised
        border.width: 1
        border.color: roll.c.line
        Text {
            id: label
            anchors.centerIn: parent
            text: vw.note ? "vel " + (vw.note.vel === undefined ? 100 : vw.note.vel)
                            + (vw.targets.length > 1 ? "  ·  " + vw.targets.length + " notes" : "") : ""
            font.family: vw.roll.c.font; font.pixelSize: Theme.size.small
            color: vw.roll.c.text
        }
    }
}
