import QtQuick
import qs

// Tailscale's copy button: laid over a machine's row at its right edge (the row's `reserve` keeps the IP beside it), its
// own background under the mouse so it reads as a button apart from the row (#5056; no border, the user's call). A click copies the IP without opening the
// row; a check takes the icon's place for a moment. The arrows (⌘⇧Space) come to it after its row.
Rectangle {
    id: b
    required property var menu      // TailscaleMenu: copy(), copied, mouseOk()
    required property string ip
    required property var row       // the MenuRow it sits on: its padding sets the button's place
    readonly property bool copied: menu.copied === ip
    property bool navSelected: false
    readonly property bool navEnabled: visible && ip !== ""
    function navActivate() { menu.copy(ip) }
    readonly property bool lit: navSelected || area.containsMouse && !MenuPointer.pointerAway

    // The row's reserve: from the button's left edge to where the row's trailing text would end
    readonly property real reserve: width - (row.pad - margin)
    readonly property real margin: Math.max(0, row.pad - 5)   // its icon where a row's check icon stands

    anchors { right: row.right; rightMargin: margin; verticalCenter: row.verticalCenter }
    z: 1   // over the row's own MouseArea: a click here copies, it doesn't open the row
    width: 28; height: 24; radius: 6
    color: lit ? Theme.sel : "transparent"
    border { width: navSelected ? 1 : 0; color: Theme.primary }   // the arrows' frame only

    Text {
        anchors.centerIn: parent
        text: Icons.g(b.copied ? "check" : "copy")
        color: b.copied ? Theme.accent : b.lit ? Theme.text : Theme.dim
        font { family: Icons.family; pixelSize: 13 }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: if (b.menu.mouseOk()) b.menu.copy(b.ip)
    }
}
