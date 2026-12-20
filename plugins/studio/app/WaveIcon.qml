import QtQuick
import QtQuick.Shapes

// A waveform's small picture (#5377): one cycle of a sine, triangle, saw or square, or "none" (a flat line: no shift),
// drawn as a line in `colour`, for StepDial's steps.
Item {
    id: icon
    property string shape: "sine"
    property color colour: "white"
    property real lineWidth: 1.4
    width: 14; height: 10

    // One cycle's points in the icon's box, a little inside it for the line's width
    function points(kind, w, h) {
        const l = 1, r = w - 1, t = 1.5, b = h - 1.5, m = h / 2, W = r - l
        if (kind === "triangle") return [Qt.point(l, m), Qt.point(l + W / 4, t), Qt.point(l + W * 3 / 4, b), Qt.point(r, m)]
        if (kind === "saw") return [Qt.point(l, b), Qt.point(l + W / 2, t), Qt.point(l + W / 2, b), Qt.point(r, t), Qt.point(r, b)]
        if (kind === "square") return [Qt.point(l, b), Qt.point(l, t), Qt.point(l + W / 2, t), Qt.point(l + W / 2, b), Qt.point(r, b), Qt.point(r, t)]
        if (kind === "none") return [Qt.point(l + 2, m), Qt.point(r - 2, m)]
        const out = []
        for (let i = 0; i <= 16; i++) out.push(Qt.point(l + W * i / 16, m - (m - t) * Math.sin(2 * Math.PI * i / 16)))
        return out
    }

    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: icon.colour
            strokeWidth: icon.lineWidth
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathPolyline { path: icon.points(icon.shape, icon.width, icon.height) }
        }
    }
}
