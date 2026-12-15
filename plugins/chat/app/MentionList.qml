import QtQuick
import qs
import "Nick.js" as Nick

// The names @ offers (#5226): a small card over the field, the one Tab or ⏎ takes lit. ↑ ↓ move it, Esc closes it, a
// click picks. The field keeps the keyboard; Composer passes the keys here.
Rectangle {
    id: root
    required property QtObject c
    property var names: []
    property int current: 0
    signal picked(string nick)
    readonly property bool shown: visible && names.length > 0
    onNamesChanged: current = 0

    width: Math.max(200, col.implicitWidth + 12)
    height: col.implicitHeight + 12
    radius: 10
    color: c.raised
    border.color: c.line; border.width: 1

    // ↑ ↓ (and ⌃P ⌃N) move, Tab ⏎ pick: true when the key was the list's
    function key(e) {
        if (!shown) return false
        const ctrl = (e.modifiers & Qt.ControlModifier) !== 0
        if (e.key === Qt.Key_Down || ctrl && e.key === Qt.Key_N) current = (current + 1) % names.length
        else if (e.key === Qt.Key_Up || ctrl && e.key === Qt.Key_P) current = (current + names.length - 1) % names.length
        else if (e.key === Qt.Key_Tab || e.key === Qt.Key_Return || e.key === Qt.Key_Enter) picked(names[current])
        else return false
        e.accepted = true
        return true
    }

    Column {
        id: col
        x: 6; y: 6
        Repeater {
            model: root.names
            Rectangle {
                required property string modelData
                required property int index
                width: Math.max(188, label.implicitWidth + 24)
                height: 30
                radius: 6
                color: root.c.rowFill(false, index === root.current, false, false, true)
                Text {
                    id: label
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    text: modelData
                    textFormat: Text.PlainText
                    font.family: root.c.font; font.pixelSize: Theme.size.text
                    color: Nick.color(modelData)
                }
                HoverHandler { onHoveredChanged: if (hovered) root.current = index; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.picked(modelData) }
            }
        }
    }
}
