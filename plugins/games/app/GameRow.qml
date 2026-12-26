import QtQuick
import qs
import qs.kit

// A row of a game's page (GamePage.qml): its glyph and name, and a setting's value at the right.
Rectangle {
    id: line
    required property QtObject c
    property real k: 1
    property var row: ({})              // { id, glyph, label, value?, off? }
    property bool picked: false
    signal pressed()

    readonly property color ink: picked ? c.bg : row.off ? c.dim : c.text
    height: Math.round(44 * k)
    radius: Math.round(10 * k)
    color: picked ? c.primary : hover.hovered ? Qt.lighter(c.solid, 1.5) : Qt.lighter(c.solid, 1.25)

    Text {
        id: glyph
        anchors { left: parent.left; leftMargin: Math.round(16 * line.k); verticalCenter: parent.verticalCenter }
        width: Math.round(20 * line.k)
        horizontalAlignment: Text.AlignHCenter
        text: line.row.glyph ? Icons.g(line.row.glyph) : ""
        color: line.ink
        font { family: Icons.familyLight; pixelSize: Math.round(18 * line.k) }
    }
    Text {
        id: label
        anchors { left: glyph.right; leftMargin: Math.round(12 * line.k); verticalCenter: parent.verticalCenter }
        width: Math.min(implicitWidth, line.width - x - Math.round(16 * line.k))
        text: line.row.label || ""
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: line.ink
        font { family: line.c.font; pixelSize: Theme.px(15 * line.k); weight: line.picked ? Theme.weight.demibold : Theme.weight.normal }
    }
    Text {
        anchors { left: label.right; leftMargin: Math.round(16 * line.k); right: parent.right; rightMargin: Math.round(16 * line.k)
                  verticalCenter: parent.verticalCenter }
        horizontalAlignment: Text.AlignRight
        text: line.row.value || ""
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: line.picked ? line.c.bg : line.c.dim
        font { family: line.c.font; pixelSize: Theme.px(14 * line.k) }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: line.pressed() }
}
