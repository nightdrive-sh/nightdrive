import QtQuick

// A large choice in a dialog: a glyph over its name, framed while it is the one the keys are on (PowerDialog,
// SharePicker). What the mouse over it means is the dialog's to say (entered): Share only lights it (#4976).
Rectangle {
    id: tile
    property string glyph: ""
    property string name: ""
    property bool current: false
    property int gap: 14
    signal entered()
    signal clicked()

    radius: 12
    color: current ? Theme.sel : area.containsMouse ? Theme.hover : "transparent"
    border { color: current ? Theme.primary : "transparent"; width: 2 }
    Column {
        anchors.centerIn: parent
        spacing: tile.gap
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: Icons.g(tile.glyph)
            color: tile.current ? Theme.accent : Theme.text
            font { family: Icons.family; pixelSize: 40 }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: tile.name
            color: tile.current ? Theme.accent : Theme.text
            font { family: Theme.font; pixelSize: Theme.size.lead }
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onEntered: tile.entered()
        onClicked: tile.clicked()
    }
}
