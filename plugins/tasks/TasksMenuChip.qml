import QtQuick
import qs

// One choice in TasksMenu.qml's rows of chips (a project, a due): a small pill with an optional glyph, lit while it is
// the picked one. The project's own colour tints its glyph, as in Tasks' sidebar.
Rectangle {
    id: chip
    property string icon: ""
    property color iconColor: Theme.dim
    property string label: ""
    property bool picked: false
    signal clicked()

    readonly property bool pointed: area.containsMouse && !MenuPointer.pointerAway
    width: row.width + 18
    height: 24
    radius: height / 2
    color: picked ? Theme.sel : pointed ? Theme.hover : "transparent"
    border.color: picked ? Theme.primary : Theme.border
    border.width: 1

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 5
        Text {
            visible: chip.icon !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(chip.icon)
            color: chip.iconColor
            font { family: Icons.family; pixelSize: 12 }
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: chip.label
            color: chip.picked ? Theme.accent : Theme.text
            font { family: Theme.font; pixelSize: Theme.size.small; weight: chip.picked ? Theme.weight.medium : Theme.weight.normal }
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: chip.clicked()
    }
}
