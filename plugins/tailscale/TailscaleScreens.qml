import QtQuick
import qs

// Screens, at the top of Tailscale's menu (#5827): one's own computers whose screen can be shown in a window here
// (ConnectScreens: on, and known to run Nightdrive's desktop). A click opens it, with dots till its window comes, which
// closes the menu (TailscaleMenu), or brings the open one forward; ✕ on an open one ends it, also while it connects.
// Nothing here moves under the pointer when a row is clicked, so a double click needs no wait (TailscaleMenu's mouseOk):
// its second press finds the row busy.
Column {
    id: s
    required property var menu          // TailscaleMenu: running, close()
    // As one string, so a read that changed nothing but `open` keeps the rows, and the arrows' selection with them
    readonly property string names: ConnectScreens.screens.map(x => x.name).join("\n")
    visible: menu.running && names !== ""
    width: parent ? parent.width : 300
    spacing: 2

    function show(name) {
        // One open already comes forward after the menu, which holds the keyboard, has gone
        if (ConnectScreens.isOpen(name)) menu.close()
        ConnectScreens.open(name)
    }

    MenuSection { title: "Screens"; bottomPadding: 4 }
    Repeater {
        model: s.names === "" ? [] : s.names.split("\n")
        delegate: Item {
            id: screen
            required property string modelData
            readonly property string screenName: modelData   // for the test
            readonly property bool open: ConnectScreens.isOpen(modelData)
            readonly property bool closing: ConnectScreens.isClosing(modelData)
            readonly property alias mainRow: row
            readonly property alias closeButton: x
            width: s.width
            height: row.height
            MenuRow {
                id: row
                width: parent.width
                icon: "monitor"
                label: screen.modelData
                detail: screen.open ? "open" : ""
                busy: screen.closing || ConnectScreens.isConnecting(screen.modelData)
                interactive: !busy
                reserve: x.reserve   // kept without the ✕ too, so the dots stay in place when it comes
                onClicked: s.show(screen.modelData)
            }
            MenuRowButton {
                id: x
                readonly property string label: "Close " + screen.modelData + "'s screen"   // `menu navkey` names it
                row: row
                icon: "x"
                iconSize: row.checkIconSize   // as the ✕ in the bar's Shared screens
                visible: screen.open && !screen.closing
                onClicked: ConnectScreens.close(screen.modelData)
            }
        }
    }
}
