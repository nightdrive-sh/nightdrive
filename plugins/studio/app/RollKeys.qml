import QtQuick
import qs

// The roll's left edge: a keyboard for a melodic track (each row's note, the scale's root marked), the drums' names for
// a drum track. A press plays the row's sound, so a row can be found by ear before drawing on it.
Item {
    id: keys
    required property QtObject c
    property var rows: []
    property real rowH: 16
    property real viewY: 0
    property bool drums: false
    signal audition(int key)
    clip: true

    Column {
        y: -keys.viewY
        width: parent.width
        Repeater {
            model: keys.rows
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: keys.width
                height: keys.rowH
                color: keys.drums ? (index % 2 ? Qt.rgba(1, 1, 1, 0.03) : "transparent")
                     : modelData.black ? Qt.rgba(0, 0, 0, 0.35) : Qt.rgba(1, 1, 1, 0.06)
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Qt.rgba(0, 0, 0, 0.3) }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right; anchors.rightMargin: 8
                    anchors.left: parent.left; anchors.leftMargin: 6
                    horizontalAlignment: keys.drums ? Text.AlignLeft : Text.AlignRight
                    elide: Text.ElideRight
                    // Every row is named in a scale (few rows), else only the Cs, as on a piano
                    visible: keys.drums || keys.rowH >= 15 && (modelData.key % 12 === 0 || keys.rows.length < 50)
                    text: modelData.name
                    font.family: keys.c.font
                    font.pixelSize: Math.min(Theme.size.body, keys.rowH - 4)
                    color: modelData.root ? keys.c.accent : keys.c.dim
                }
                TapHandler { onPressedChanged: if (pressed) keys.audition(modelData.key) }
            }
        }
    }
    Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: keys.c.divider }
}
