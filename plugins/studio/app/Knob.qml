import QtQuick
import QtQuick.Shapes
import qs

// A round control for an amount (how long, how wide, how much reverb), where a slider's length would only take room:
// an arc from lower left to lower right, its name under it, and what it does at either end in plain words ("Short ·
// Long"). Drag up or down to turn it (⇧ for fine steps), scroll, or click on the arc to go straight there; a double
// click puts it back to its default. The value shows in the middle while the pointer is on it. started and finished
// frame a turn (one undo step), moved comes on every change, as MacroSlider's. `ghost` (0–1, or -1 for none) is where a
// MIDI keyboard's knob is while it hasn't caught the value yet (Recorder.qml's pick-up): a faint ring on the arc there.
// `centred` is for a value whose middle is its rest (Pan): the arc fills from 12 o'clock towards either side.
Item {
    id: knob
    required property QtObject c
    property string label
    property string from: ""
    property string to: ""
    property real value: 0
    property real reset: 0.5
    property color fill: c.primary
    property real size: 50                 // the arc's outer diameter
    property real topPad: 8                // room above the arc, so a row of knobs doesn't sit on what's over it
    property real ghost: -1
    property bool centred: false
    property string valueText: Math.round(value * 100)   // shown in the middle while the pointer is on it
    signal moved(real v)
    signal started()
    signal finished()
    objectName: "knob:" + label            // shell.qml's turnKnob finds it by its name (checks over IPC)
    implicitWidth: Math.max(size + 24, ends.implicitWidth + 4, name.implicitWidth + 4)
    implicitHeight: topPad + size + 5 + name.implicitHeight + (ends.visible ? 3 + ends.implicitHeight : 0)

    // A full turn of the drag: 160 px from one end to the other, four times that with ⇧
    readonly property real dragSpan: 160
    readonly property real fineFactor: 4
    readonly property real sweep: 270      // the arc's degrees; the gap is at the bottom
    readonly property bool active: area.containsMouse || area.pressed
    readonly property real thickness: 4

    function clamp(v) { return Math.max(0, Math.min(1, v)) }

    // ---- Turning, shared by the mouse and turn() (IPC checks), so a check goes through what a hand does

    property real startY: 0
    property real startValue: 0
    property bool fine: false
    function begin(y, fineNow) { startY = y; startValue = value; fine = fineNow; started() }
    function drag(y, fineNow) {
        // ⇧ pressed or let go mid-turn: carry on from where it is, so the value doesn't jump
        if (fineNow !== fine) { startY = y; startValue = value; fine = fineNow }
        const v = clamp(startValue + (startY - y) / (dragSpan * (fine ? fineFactor : 1)))
        if (v !== value) moved(v)
    }
    function end() { finished() }
    function turn(dy, fineNow) { begin(0, fineNow); drag(-dy, fineNow); end() }

    // The value under a point on the arc, or -1 off it (the middle, outside, or the gap's middle)
    function valueAt(x, y) {
        const dx = x - dial.width / 2, dy = y - dial.height / 2
        const r = Math.sqrt(dx * dx + dy * dy)
        if (r < size / 2 - 12 || r > size / 2 + 6) return -1
        const deg = Math.atan2(dx, -dy) * 180 / Math.PI       // clockwise from the top
        const half = sweep / 2
        if (Math.abs(deg) > half) return Math.abs(deg) > half + 20 ? -1 : (deg < 0 ? 0 : 1)
        return (deg + half) / sweep
    }

    Item {
        id: dial
        anchors.horizontalCenter: parent.horizontalCenter
        y: knob.topPad
        width: knob.size; height: knob.size

        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {          // the track
                strokeColor: Qt.rgba(1, 1, 1, knob.active ? 0.14 : 0.08)
                strokeWidth: knob.thickness
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                PathAngleArc { centerX: knob.size / 2; centerY: knob.size / 2; radiusX: (knob.size - knob.thickness) / 2; radiusY: radiusX
                               startAngle: 90 + (360 - knob.sweep) / 2; sweepAngle: knob.sweep }
            }
        }
        Shape {
            anchors.fill: parent
            visible: knob.centred ? Math.abs(knob.value - 0.5) > 0.001 : knob.value > 0.001
            opacity: area.pressed ? 1 : 0.85
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: knob.fill
                strokeWidth: knob.thickness
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                PathAngleArc { centerX: knob.size / 2; centerY: knob.size / 2; radiusX: (knob.size - knob.thickness) / 2; radiusY: radiusX
                               startAngle: knob.centred ? 270 : 90 + (360 - knob.sweep) / 2
                               sweepAngle: knob.sweep * (knob.centred ? knob.value - 0.5 : knob.value) }
            }
        }
        // The pointer: a short tick inside the arc at the value, so the turn reads at a glance
        Rectangle {
            id: tick
            readonly property real inset: knob.thickness + 3
            width: 2; height: knob.size * 0.2; radius: 1
            x: (knob.size - width) / 2; y: inset
            color: knob.c.text
            transform: Rotation { origin.x: 1; origin.y: knob.size / 2 - tick.inset; angle: knob.sweep * (knob.value - 0.5) }
            visible: !knob.active
        }
        // The keyboard's knob, not caught yet: a ring on the arc where it is, so it shows which way to turn it
        Rectangle {
            readonly property real a: knob.sweep * (knob.ghost - 0.5) * Math.PI / 180
            readonly property real r: (knob.size - knob.thickness) / 2
            objectName: "ghost"
            visible: knob.ghost >= 0
            width: 10; height: 10; radius: 5
            x: knob.size / 2 + r * Math.sin(a) - width / 2
            y: knob.size / 2 - r * Math.cos(a) - height / 2
            color: "transparent"
            border.color: knob.c.text; border.width: 1.5
            opacity: 0.6
        }
        Text {
            anchors.centerIn: parent
            visible: knob.active
            text: knob.valueText
            font.family: knob.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
            color: knob.c.title
        }
    }
    Text {
        id: name
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: dial.bottom; anchors.topMargin: 5
        text: knob.label
        font.family: knob.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
        color: knob.active ? knob.c.title : knob.c.text
    }
    Text {
        id: ends
        visible: knob.from !== "" || knob.to !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: name.bottom; anchors.topMargin: 3
        text: knob.from + " · " + knob.to
        font.family: knob.c.font; font.pixelSize: Theme.size.caption
        color: knob.c.faint
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.SizeVerCursor
        preventStealing: true
        onPressed: m => {
            const p = mapToItem(dial, m.x, m.y)
            const v = knob.valueAt(p.x, p.y)
            knob.begin(m.y, (m.modifiers & Qt.ShiftModifier) !== 0)
            // A click on the arc goes there, and a drag carries on from it
            if (v >= 0) { knob.moved(v); knob.startValue = v }
        }
        onPositionChanged: m => { if (pressed) knob.drag(m.y, (m.modifiers & Qt.ShiftModifier) !== 0) }
        onReleased: knob.end()
        onCanceled: knob.end()
        onDoubleClicked: { knob.started(); knob.moved(knob.reset); knob.finished() }
        onWheel: w => {
            const step = (w.modifiers & Qt.ShiftModifier) ? 0.01 : 0.03
            const d = w.angleDelta.y || w.angleDelta.x      // ⇧ turns a wheel's y into x on some systems
            if (!d) return
            knob.started()
            knob.moved(knob.clamp(knob.value + (d > 0 ? step : -step)))
            knob.finished()
        }
    }
}
