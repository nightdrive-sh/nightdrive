import QtQuick
import QtQuick.Effects

// The demo's two shadows under each of Ask Claude's boxes (AskClaudePanel's card and field, #5486): a wide soft one
// and a near one. Beside its box rather than in it, so the box can clip its content; it follows the box's opacity,
// and its pop and lift when the box moves as the start's card does.
Item {
    id: sh
    required property Item of
    property real parentY: 0          // where the box's parent sits in the shadow's parent
    property real lift: 0
    property real pop: 1
    property real skip: 0             // the box starts this far down its item (the fold's gap above the field)
    property int radius: 16
    opacity: of.opacity
    x: of.x; y: parentY + of.y + skip; width: of.width; height: Math.max(0, of.height - skip)
    transform: [Scale { origin.x: sh.width / 2; origin.y: sh.height; xScale: sh.pop; yScale: sh.pop }, Translate { y: sh.lift }]
    RectangularShadow { anchors.fill: parent; radius: sh.radius; blur: 28; offset.y: 14; color: Qt.rgba(0, 0, 0, 0.5) }
    RectangularShadow { anchors.fill: parent; radius: sh.radius; blur: 6; offset.y: 2; color: Qt.rgba(0, 0, 0, 0.35) }
}
