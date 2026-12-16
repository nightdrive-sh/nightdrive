import QtQuick
import qs
import qs.kit

// A quiet button that opens a list to pick from (the transport bar's grid and scale, #5312): what is picked, then a
// chevron that says a list opens. No ground or edge until the pointer is on it, as the bar's icon buttons, 36 high as
// they are. maxWidth caps it: a long name (a scale's) ends in an ellipsis rather than reaching Play in the middle.
Rectangle {
    id: root
    required property QtObject c
    property string text
    property string tip: ""
    property string keys: ""
    property real maxWidth: Infinity
    readonly property alias hovered: hover.hovered
    signal clicked()
    implicitWidth: Math.min(maxWidth, label.implicitWidth + chevron.implicitWidth + 6 + 24)
    implicitHeight: 36
    radius: height / 2
    z: hovered ? 1 : 0
    color: hovered ? c.hover : Qt.rgba(c.hover.r, c.hover.g, c.hover.b, 0)
    Behavior on color { ColorAnimation { duration: 120 } }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
    Text {
        id: label
        anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter
        width: Math.max(0, Math.min(implicitWidth, root.width - 24 - chevron.implicitWidth - 6))
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: root.text
        font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.medium
        color: root.hovered ? root.c.title : root.c.text
    }
    Text {
        id: chevron
        anchors.left: label.right; anchors.leftMargin: 6; anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: Icons.g("chevron-down"); font.family: Icons.familyLight; font.pixelSize: 13
        color: root.c.dim
    }
    Tip {
        y: parent.height + 8
        c: root.c; text: root.tip; keys: root.keys; hovered: root.hovered
    }
}
