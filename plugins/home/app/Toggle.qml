import QtQuick

// On or off, as the kit's menus draw a setting (AppMenu's checked)
Rectangle {
    id: root
    required property QtObject c
    property bool on: false
    property color track: c.line         // off; a highlighted block's is the theme's (BlockFrame.track)
    signal toggled()
    width: 36; height: 22; radius: 11
    color: on ? c.primary : track
    Behavior on color { ColorAnimation { duration: 120 } }
    Rectangle {
        width: 16; height: 16; radius: 8
        anchors.verticalCenter: parent.verticalCenter
        x: root.on ? parent.width - width - 3 : 3
        color: root.on ? root.c.solid : root.c.dim
        Behavior on x { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
    }
    MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: root.toggled() }
}
