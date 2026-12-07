import QtQuick
import qs

// − N +: a number changed by one (how many copies). Its face is the kit's AppStepper's (#4467: value, from, to,
// changed(n)), which takes its place once it has landed in dev: the app sets value from changed.
Rectangle {
    id: root
    required property QtObject c
    property int value: 1
    property int from: 1
    property int to: 99
    signal changed(int value)
    function step(d) {
        const n = Math.max(from, Math.min(to, value + d))
        if (n !== value) changed(n)
    }
    implicitWidth: row.implicitWidth
    implicitHeight: 32
    radius: 8
    color: c.raised
    border.width: 1
    border.color: c.divider

    component Side: Item {
        id: side
        required property string glyph
        required property int by
        readonly property bool can: by < 0 ? root.value > root.from : root.value < root.to
        width: 36; height: root.implicitHeight
        Rectangle { anchors.fill: parent; anchors.margins: 3; radius: 6; color: hover.hovered && side.can ? root.c.hover : "transparent" }
        Text {
            anchors.centerIn: parent
            text: Icons.g(side.glyph); font.family: Icons.family; font.pixelSize: 13
            color: side.can ? root.c.text : root.c.faint
            opacity: side.can ? 1 : 0.5
        }
        HoverHandler { id: hover; enabled: side.can; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: root.step(side.by) }
    }
    Row {
        id: row
        Side { glyph: "minus"; by: -1 }
        Text {
            width: 48; height: root.implicitHeight
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            text: root.value
            font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
            font.features: { "tnum": 1 }
            color: root.c.title
        }
        Side { glyph: "plus"; by: 1 }
    }
}
