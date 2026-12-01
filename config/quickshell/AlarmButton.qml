import QtQuick

// A rounded button of the alarm card (AlarmCard.qml): Acknowledge, Acknowledge all.
Rectangle {
    id: btn
    property string label: ""
    signal clicked()
    width: text.implicitWidth + 28
    height: 32
    radius: 16
    color: area.containsMouse ? Theme.sel : "transparent"
    border { width: 1; color: area.containsMouse ? Theme.primary : Theme.border }
    Text {
        id: text
        anchors.centerIn: parent
        text: btn.label
        color: Theme.accent
        font { family: Theme.font; pixelSize: Theme.size.body }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: btn.clicked()
    }
}
