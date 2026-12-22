import QtQuick
import qs
import "curvehandles.js" as Handles

// The points on the picked tile's curve over the sound (#5370), dragged with the mouse: each turns the same knobs as the
// tile under it, and stays under the pointer as it does (curvehandles.js). ⇧ goes finer, a double click puts a point's
// knobs back to the preset's place, as on a knob, and a click alone changes nothing. The point the pointer is near grows
// and says its value. One MouseArea for them all: the points move and hide while one is dragged, and two may be close,
// where the nearest is taken.
Item {
    id: hs
    required property QtObject c
    property string curve: ""               // the picked tile's id (synthrows.js ROWS)
    property var m: null                    // the mapped setting
    property var presetAt: ({})             // where a double click puts a knob (synthrows.js presetKnobs)
    property string sound: ""               // whose sound it is: another one mid-drag ends the drag
    property color colour: c.primary
    property real total: 4.0                // as SoundScope.qml's
    property real hold: 2.0
    property real inset: 6                  // the room it leaves over and under the drawing (scope.js TOP)
    signal started()
    signal finished()
    signal change(var knobs)                // the knobs' new places, by key

    readonly property int reach: 18         // px from a point's middle that still take hold of it
    readonly property int slack: 5          // px a point with two ways moves before each way counts
    readonly property real fineFactor: 4    // ⇧, as Knob.qml's
    readonly property var points: Handles.points(curve)
    readonly property var spots: m ? points.map(p => spot(p)) : []      // each point's {x, y}, or null
    property int held: -1                   // the point being dragged
    readonly property int near: held >= 0 ? held : area.containsMouse ? nearest(area.mouseX - area.past, area.mouseY) : -1

    function spot(p) {
        const a = Handles.at(curve, p.id, m, total, hold)
        return a ? { x: a.t / total * width, y: height - inset - a.v * (height - 2 * inset) } : null
    }
    function nearest(x, y) {
        let best = -1, d = reach
        for (let i = 0; i < spots.length; i++) {
            if (!spots[i]) continue
            const r = Math.hypot(spots[i].x - x, spots[i].y - y)
            if (r <= d) { d = r; best = i }
        }
        return best
    }
    // Another tile picked mid-drag (a keyboard's ▲ ▼): the point held is gone
    onCurveChanged: end()
    // Another track picked, a song opened or an undo mid-drag: the next move would write the old sound's level into it
    onSoundChanged: end()

    // ---- The drag. Measured from where it began, so a value stopped at its end comes back where the pointer turned

    property var from: null                 // the sound as the drag began
    property point start
    property bool fine: false
    property bool xFree: false              // each way once it has moved (past the slack, for a point with two)
    property bool yFree: false
    property bool turning: false            // the first change made: only then an undo step, so a click leaves none
    function begin(i, x, y, fineNow) {
        held = i
        from = m; start = Qt.point(x, y); fine = fineNow
        xFree = yFree = turning = false
    }
    function drag(x, y, fineNow) {
        if (held < 0) return
        const p = points[held]
        // ⇧ pressed or let go mid-drag: carry on from where it is
        if (fineNow !== fine) { from = m; start = Qt.point(x, y); fine = fineNow }
        // Straight up on Brightness's peak is meant for Peak alone: the few px a hand drifts sideways leave Rise be
        const s = p.x && p.y ? slack : 0
        if (p.x && !xFree && Math.abs(x - start.x) > s) { xFree = true; start.x += x > start.x ? s : -s }
        if (p.y && !yFree && Math.abs(y - start.y) > s) { yFree = true; start.y += y > start.y ? s : -s }
        if (!xFree && !yFree) return
        const k = fine ? fineFactor : 1
        if (!turning) { turning = true; started() }
        change(Handles.moved(curve, p.id, from, xFree ? (x - start.x) / k / width * total : null,
                             yFree ? (start.y - y) / k / (height - 2 * inset) : null, total, hold))
    }
    function end() {
        if (held < 0) return
        held = -1; from = null
        if (turning) { turning = false; finished() }
    }
    function reset(i) {
        const o = {}
        for (const key of [points[i].x, points[i].y]) if (key && presetAt[key] !== undefined) o[key] = presetAt[key]
        started(); change(o); finished()
    }

    Repeater {
        model: hs.points
        delegate: Rectangle {
            required property int index
            required property var modelData
            readonly property var at: hs.spots[index] || null
            readonly property bool active: hs.near === index
            objectName: "point:" + modelData.id
            visible: at !== null
            width: active ? 14 : 9; height: width; radius: width / 2
            x: (at ? at.x : 0) - width / 2; y: (at ? at.y : 0) - height / 2
            color: active ? hs.colour : hs.c.solid
            border.color: hs.colour; border.width: 2
        }
    }
    // The value beside the point near the pointer: under it when it is high in the picture, kept inside the sides
    Rectangle {
        id: tag
        objectName: "pointValue"
        readonly property var at: hs.near >= 0 ? hs.spots[hs.near] || null : null
        visible: at !== null
        width: words.implicitWidth + 14; height: words.implicitHeight + 6; radius: 6
        x: at ? Math.max(0, Math.min(hs.width - width, at.x + 14)) : 0
        y: at ? (at.y > height + 14 ? at.y - height - 10 : at.y + 12) : 0
        color: hs.c.solid
        border.color: hs.c.line
        Text {
            id: words
            anchors.centerIn: parent
            text: tag.at && hs.m ? Handles.words(hs.curve, hs.points[hs.near], hs.m) : ""
            font.family: hs.c.font; font.pixelSize: Theme.size.small; color: hs.c.text
        }
    }
    MouseArea {
        id: area
        // A little past the picture's sides, as a point where the key goes down is half outside it
        readonly property int past: 8
        x: -past; width: hs.width + 2 * past; height: hs.height
        enabled: hs.points.length > 0
        hoverEnabled: true
        preventStealing: true
        cursorShape: {
            const p = hs.near >= 0 ? hs.points[hs.near] : null
            return !p ? Qt.ArrowCursor : p.x && p.y ? Qt.SizeAllCursor : p.x ? Qt.SizeHorCursor : Qt.SizeVerCursor
        }
        onPressed: e => {
            const i = hs.nearest(e.x - past, e.y)
            if (i < 0) { e.accepted = false; return }
            hs.begin(i, e.x - past, e.y, (e.modifiers & Qt.ShiftModifier) !== 0)
        }
        onPositionChanged: e => { if (pressed) hs.drag(e.x - past, e.y, (e.modifiers & Qt.ShiftModifier) !== 0) }
        onReleased: hs.end()
        onCanceled: hs.end()
        onDoubleClicked: e => { const i = hs.nearest(e.x - past, e.y); hs.end(); if (i >= 0) hs.reset(i) }
    }
}
