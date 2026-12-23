import QtQuick
import qs

// The look a row of Ferry's menu has whatever it is of (FerryReceivedRow, FerryWaiting): a divider over it that starts
// at the text, as in the phone's app, its highlight, and at the left its tile with an icon (or a picture laid in it).
Item {
    id: f
    property bool first: false
    property bool lit: false
    property bool navSelected: false
    property string icon: ""             // "" while the tile has a picture
    Rectangle {
        visible: !f.first
        anchors { left: parent.left; leftMargin: 62; right: parent.right; rightMargin: 12 }
        height: 1
        color: Qt.rgba(Theme.border.r, Theme.border.g, Theme.border.b, 0.6)
    }
    Rectangle {
        anchors { fill: parent; leftMargin: 4; rightMargin: 4 }
        radius: 10
        color: f.lit ? Theme.hover : "transparent"
        border { width: f.navSelected ? 1 : 0; color: Theme.primary }
    }
    Rectangle {
        anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
        width: 40; height: 40; radius: 10
        color: Theme.sel
        Text {
            anchors.centerIn: parent
            text: f.icon ? Icons.g(f.icon) : ""
            color: Theme.accent
            font { family: Icons.family; pixelSize: 19 }
        }
    }
}
