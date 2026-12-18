import QtQuick
import QtQuick.Shapes

// The feed glyph (a dot and two arcs) drawn in parts, so each can light on its own: while running they light one after
// another, the dot, the inner arc, the outer arc, then all dim for a beat, a signal building up, looping (Reader's Add
// waiting for a feed, #5451). A font glyph can only turn as a whole, which read as a spinner for a thing that isn't one.
// Stopped, every part is lit, as the glyph at rest. tint is the glyph's colour; an unlit part is it, faded.
Item {
    id: root
    property color tint: "white"
    property real size: 15
    property bool running: false
    property int interval: 260          // a step; four make a round
    // The step the round is on: 0 the dot alone, 1 and the inner arc, 2 and the outer, 3 all dim
    property int step: 2
    readonly property real dimOpacity: 0.28
    implicitWidth: size
    implicitHeight: size

    // The parts' centre and radii in the box, as the font's rss glyph has them: the arcs round the dot, all inside it
    readonly property real cx: size * 0.16
    readonly property real cy: size * 0.84
    readonly property real stroke: Math.max(1, size * 0.085)
    readonly property real dot: size * 0.1
    readonly property real r1: size * 0.38
    readonly property real r2: size * 0.66

    function lit(part) { return !running || (step < 3 && part <= step) }

    Timer {
        interval: root.interval; repeat: true; running: root.running
        onTriggered: root.step = (root.step + 1) % 4
    }
    // Each round starts from the dot alone; stopped, all come back lit
    onRunningChanged: step = running ? 0 : 2

    // A shape too, not a Rectangle: one this small with a radius came out a rounded square
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        opacity: root.lit(0) ? 1 : root.dimOpacity
        Behavior on opacity { NumberAnimation { duration: 140 } }
        ShapePath {
            fillColor: root.tint; strokeColor: "transparent"
            PathAngleArc { centerX: root.cx; centerY: root.cy; radiusX: root.dot; radiusY: root.dot; startAngle: 0; sweepAngle: 360 }
        }
    }
    Repeater {
        model: [root.r1, root.r2]
        Shape {
            required property real modelData
            required property int index
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            opacity: root.lit(index + 1) ? 1 : root.dimOpacity
            Behavior on opacity { NumberAnimation { duration: 140 } }
            ShapePath {
                strokeColor: root.tint; strokeWidth: root.stroke; fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                startX: root.cx; startY: root.cy - modelData
                PathArc { x: root.cx + modelData; y: root.cy; radiusX: modelData; radiusY: modelData }
            }
        }
    }
}
