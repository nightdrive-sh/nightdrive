import QtQuick
import QtQuick.Shapes
import qs
import qs.kit

// A round control for an amount (how long, how wide, how much reverb), where a slider's length would only take room:
// an arc from lower left to lower right and its name under it (no words for either end: #5311 took them away as
// clutter, the name and the turn say enough). Drag up or down to turn it (⇧ for fine steps) or scroll; a double click
// puts it back to its default. A click alone changes nothing: going straight to the clicked point on the arc made a
// press to start a drag jump the value (Reverb 8 → 98, #5334). The value shows in the middle while the pointer is on it. started and finished
// frame a turn (one undo step), moved comes on every change, as MacroSlider's. `ghost` (0–1, or -1 for none) is where a
// MIDI keyboard's knob is while it hasn't caught the value yet (Recorder.qml's pick-up): a faint ring on the arc there.
// `touched`: a Komplete Kontrol A's knob that turns this one has a finger on it (#5424): a soft ring in the theme's
// colour round the dial, so the hand sees what it is about to turn.
// `centred` is for a value whose middle is its rest (Pan): the arc fills from 12 o'clock towards either side.
Item {
    id: knob
    required property QtObject c
    property string label
    property real value: 0
    property real reset: 0.5
    property color fill: c.primary
    property real size: 50                 // the arc's outer diameter
    property real topPad: 8                // room above the arc, so a row of knobs doesn't sit on what's over it
    property real ghost: -1
    property bool touched: false
    property bool centred: false
    property string valueText: Math.round(value * 100)   // shown in the middle while the pointer is on it
    property string tip: ""                // the value in its units over the knob, while it is under the pointer or
                                           // turned (an effect's "+4.8 dB", "1/8 dotted": #5299); none when empty
    // Turned by the wheel's up and down: off in a column that scrolls (VScroll.qml), whose wheel it would take (#5350)
    property bool wheel: true
    signal moved(real v)
    signal started()
    signal finished()
    objectName: "knob:" + label            // shell.qml's turnKnob finds it by its name (checks over IPC)
    implicitWidth: Math.max(size + 24, name.implicitWidth + 4)
    implicitHeight: topPad + size + 5 + name.implicitHeight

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

    Item {
        id: dial
        anchors.horizontalCenter: parent.horizontalCenter
        y: knob.topPad
        width: knob.size; height: knob.size

        // The keyboard's knob touched: a ring just outside the arc, faded in and out so a brush of the finger doesn't
        // flash; under the ghost's, which sits on the arc
        Rectangle {
            objectName: "touchRing"
            anchors.centerIn: parent
            width: knob.size + 8; height: width; radius: width / 2
            color: Qt.rgba(knob.c.primary.r, knob.c.primary.g, knob.c.primary.b, 0.08)
            border.color: knob.c.primary; border.width: 1.5
            opacity: knob.touched ? 0.7 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 120 } }
        }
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
    Tip {
        anchors.horizontalCenter: dial.horizontalCenter
        y: -height - 2
        c: knob.c; text: knob.tip; hovered: knob.active
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.SizeVerCursor
        preventStealing: true
        onPressed: m => knob.begin(m.y, (m.modifiers & Qt.ShiftModifier) !== 0)
        onPositionChanged: m => { if (pressed) knob.drag(m.y, (m.modifiers & Qt.ShiftModifier) !== 0) }
        onReleased: knob.end()
        onCanceled: knob.end()
        onDoubleClicked: { knob.started(); knob.moved(knob.reset); knob.finished() }
        onWheel: w => {
            const shift = (w.modifiers & Qt.ShiftModifier) !== 0
            const step = shift ? 0.01 : 0.03
            // ⇧ turns a wheel's y into x on some systems; else a sideways swipe isn't a turn but the panel's scroll
            // (HScroll.qml, #5350), and passes on to it, as the wheel does where the knobs leave it to their column
            const d = knob.wheel ? w.angleDelta.y || (shift ? w.angleDelta.x : 0) : 0
            if (!d) { w.accepted = false; return }
            knob.started()
            knob.moved(knob.clamp(knob.value + (d > 0 ? step : -step)))
            knob.finished()
        }
    }
}
