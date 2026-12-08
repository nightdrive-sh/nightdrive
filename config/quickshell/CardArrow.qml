import QtQuick
import QtQuick.Shapes

// The arrow under a card that floats above the bottom bar, at what it belongs to: Ask Claude's conversation
// (ToastStack.qml) and a quick task's card (SessionsQuickTip.qml). Place its y on the card's bottom border
// (card.y + card.height - border) and its x where it points, less half its width.
// Two filled triangles, no strokes, so there are no line ends to meet the card's edge badly. The outer one in the
// border's colour starts on the card's bottom border (as thick as it) and runs on from it; the inner one, the card's
// shade made opaque, covers that border between the slanted sides, so the edge opens where the arrow comes out
Shape {
    id: arrow
    property real border: 1                // the card's border: how thick
    property color borderColor: Theme.border
    property color color: Theme.bg         // the card's
    readonly property int below: 9         // how far it reaches under the card
    readonly property real h: below + border
    readonly property real half: width / 2
    // How much higher the inner tip is: the border's thickness across the slanted side
    readonly property real inset: border * Math.sqrt(1 + (half / h) * (half / h))
    readonly property real innerHalf: half * (h - inset) / h
    width: 18
    height: h
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
        strokeWidth: -1
        fillColor: arrow.borderColor
        startX: 0; startY: 0
        PathLine { x: arrow.width; y: 0 }
        PathLine { x: arrow.half; y: arrow.h }
        PathLine { x: 0; y: 0 }
    }
    ShapePath {
        strokeWidth: -1
        fillColor: Qt.rgba(arrow.color.r, arrow.color.g, arrow.color.b, 1)
        startX: arrow.half - arrow.innerHalf; startY: 0
        PathLine { x: arrow.half + arrow.innerHalf; y: 0 }
        PathLine { x: arrow.half; y: arrow.h - arrow.inset }
        PathLine { x: arrow.half - arrow.innerHalf; y: 0 }
    }
}
