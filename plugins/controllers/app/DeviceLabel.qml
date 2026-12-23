import QtQuick
import qs

// A game controller's action in words beside its body, at the end of the control's line (PadBody). A click picks it, as
// one on the control does.
Rectangle {
    id: root
    required property var view
    required property var control
    readonly property QtObject c: view.c
    readonly property var entry: view.away ? null : view.store.entry(view.device.id, control.id)
    readonly property bool picked: view.picked === control.id
    readonly property bool leftward: control.side === "l"
    readonly property real room: (leftward || control.side === "r" ? 192 : 240) * view.unit + 30     // a little into the page's margin
    signal clicked()

    width: Math.min(room, row.implicitWidth + 16)
    height: row.implicitHeight + 8
    y: control.ly * view.unit - height / 2
    x: leftward ? 192 * view.unit - width : control.side === "r" ? 808 * view.unit : (control.x + control.w / 2) * view.unit - width / 2
    radius: 8
    color: picked ? c.sel : hover.hovered ? c.hover : "transparent"

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 8
        layoutDirection: root.leftward ? Qt.RightToLeft : Qt.LeftToRight
        Text {
            id: glyph
            textFormat: Text.PlainText
            visible: !!root.entry
            anchors.verticalCenter: parent.verticalCenter
            text: root.entry ? Icons.g(root.entry.icon) : ""
            font.family: Icons.familyLight; font.pixelSize: 16
            color: root.picked ? root.c.accent : root.c.dim
        }
        Text {
            textFormat: Text.PlainText
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, root.room - 16 - (glyph.visible ? glyph.width + 8 : 0))
            elide: Text.ElideRight
            text: root.entry ? root.entry.short : root.view.away ? root.control.name : "No action"
            font.family: root.c.font
            font.pixelSize: Theme.size.body
            color: root.picked ? root.c.title : root.entry ? root.c.text : root.c.faint
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler { onTapped: root.clicked() }
}
