import QtQuick

// A small round-ended button in a menu, outlined till it is lit: MenuHeader's action (Clear) and tool (Settings), and a
// reminder's Later and Done (RemindMenuSection.qml). The large ones are MenuButton.
//   icon, label, onClicked
//   on: lit while what it opened is open; usable: false dims it and takes no clicks
// Keyboard navigation (⌘⇧Space) comes with it; navEnabled: false where something else has its stop.
Rectangle {
    id: p
    property string icon: ""
    property string label: ""       // `menu navkey` names it by this too
    property bool on: false
    property bool usable: true
    property bool navSelected: false
    property bool navEnabled: visible && usable
    function navActivate() { p.clicked() }
    signal clicked()
    readonly property bool lit: usable && (on || navSelected || area.containsMouse && !MenuPointer.pointerAway)

    width: label !== "" ? content.width + 18 : height
    height: 20
    radius: height / 2
    color: lit ? Theme.sel : "transparent"
    border { width: 1; color: lit ? Theme.primary : Theme.border }
    opacity: usable ? 1 : 0.4
    Row {
        id: content
        anchors.centerIn: parent
        spacing: 5
        Text {
            visible: p.icon !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(p.icon)
            color: p.lit ? Theme.accent : Theme.dim
            font { family: Icons.family; pixelSize: 11 }
        }
        Text {
            visible: p.label !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: p.label.toUpperCase()
            color: p.lit ? Theme.accent : Theme.dim
            font { family: Theme.font; pixelSize: Theme.px(9); letterSpacing: 0.8 }
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        enabled: p.usable
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: p.clicked()
    }
}
