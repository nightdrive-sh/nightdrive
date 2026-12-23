import QtQuick

// A small button laid over a MenuRow's right edge, doing something else than the row does: Tailscale's copy
// (TailscaleCopy.qml), ✕ on a screen open here (ScreenshareMenu.qml). A sibling of the row, not its child, and the row's
// `reserve` keeps its detail clear of it:
//   MenuRow { id: row; reserve: x.reserve; … }  MenuRowButton { id: x; row: row; icon: "x"; onClicked: … }
// Its own background under the mouse so it reads as a button apart from the row (#5056; no border, the user's call). The
// arrows (⌘⇧Space) come to it after its row.
Rectangle {
    id: b
    required property var row       // the MenuRow it sits on: its check icon's place sets the button's
    property string icon: ""
    property int iconSize: 13
    property color iconColor: lit ? Theme.text : Theme.dim
    property bool navSelected: false
    property bool navEnabled: visible
    signal clicked()
    function navActivate() { b.clicked() }
    readonly property bool lit: navSelected || area.containsMouse && !MenuPointer.pointerAway

    // The row's reserve: from the button's left edge to the row's right edge, where its trailing text would end
    readonly property real reserve: width + margin
    // Its icon centred where a row's check icon stands (at the row's edge): the button reaches into the row's highlight room
    readonly property real margin: row.checkIconSize / 2 - width / 2

    anchors { right: row.right; rightMargin: margin; verticalCenter: row.verticalCenter }
    z: 1   // over the row's own MouseArea: a click here isn't the row's
    width: 28; height: 24; radius: 6
    color: lit ? Theme.sel : "transparent"
    border { width: navSelected ? 1 : 0; color: Theme.primary }   // the arrows' frame only

    Text {
        anchors.centerIn: parent
        text: Icons.g(b.icon)
        color: b.iconColor
        font { family: Icons.family; pixelSize: b.iconSize }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: b.clicked()
    }
}
