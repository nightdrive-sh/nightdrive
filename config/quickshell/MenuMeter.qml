import QtQuick

// A meter in a menu: its label and value over a bar, and a note under it (System's CPU and memory, a Claude plan's
// windows).
Column {
    id: r
    property string label: ""
    property string value: ""
    property real frac: 0              // 0..1
    property string note: ""
    property bool caps: false          // the label in capitals
    property color color: Theme.accent
    property color valueColor: color

    width: parent ? parent.width : 300
    spacing: 5
    Item {
        width: parent.width; height: 18
        Text {
            anchors { left: parent.left; verticalCenter: parent.verticalCenter }
            text: r.caps ? r.label.toUpperCase() : r.label
            textFormat: Text.PlainText
            color: Theme.text
            font { family: Theme.font; pixelSize: Theme.size.body; letterSpacing: r.caps ? 0.6 : 0 }
        }
        Text {
            anchors { right: parent.right; verticalCenter: parent.verticalCenter }
            text: r.value
            color: r.valueColor
            font { family: Theme.font; pixelSize: Theme.size.body; bold: true }
        }
    }
    Rectangle {
        width: parent.width; height: 6; radius: 3
        color: Theme.border
        Rectangle {
            width: parent.width * Math.min(1, Math.max(0, r.frac)); height: parent.height; radius: 3
            color: r.color
        }
    }
    MenuNote { text: r.note }
}
