import QtQuick
import Quickshell
import Quickshell.Wayland

// A dialog of the desktop's own over everything: the whole screen under a scrim, and a card in its middle with what the
// dialog puts in it (PowerDialog, SharePicker, CodeDialog, ClaudeWrite, AirPodsSettings). It has the keyboard while it is
// open: the keys come as key(event), Esc's meaning too, and a click outside the card as clickedOutside. The dialog's
// show() sets what it shows and its screen, then calls present().
// ClaudeConfirm isn't one: its window is only as large as its card, and takes the keyboard later (#4760).
PanelWindow {
    id: dlg
    default property alias content: card.data
    property bool open: false
    property real cardWidth: 0
    property real cardHeight: 0
    property var place: null            // the card's corner ({ x, y }) instead of the middle of the screen
    signal key(var event)
    signal clickedOutside()

    function present() { open = true; takeKeys() }
    function takeKeys() { keys.forceActiveFocus() }

    visible: open
    anchors { top: true; bottom: true; left: true; right: true }
    color: "#99000000"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

    MouseArea { anchors.fill: parent; onClicked: dlg.clickedOutside() }
    Item {
        id: keys
        focus: true
        Keys.onPressed: e => dlg.key(e)
    }
    // The kit's dialog card, as ClaudeConfirm's (#4917): radius 14 and a 1 px edge (#4976)
    Rectangle {
        id: card
        anchors.centerIn: dlg.place ? undefined : parent
        x: dlg.place ? dlg.place.x : 0
        y: dlg.place ? dlg.place.y : 0
        width: dlg.cardWidth
        height: dlg.cardHeight
        radius: 14
        color: Theme.launcherBg
        border { color: Theme.primary; width: 1 }
        MouseArea { anchors.fill: parent }   // a click on the card isn't one outside it
    }
}
