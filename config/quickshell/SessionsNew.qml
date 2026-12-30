import QtQuick
import Quickshell.Io

// The bottom bar's + (#3792), after its last chip: a click opens today's tasks above it (SessionsNewPanel.qml), to
// start one, or a new session. It goes with the bar's sessions, and off alone too (Settings › Bottom bar ›
// New session button, #6358): a key of the user's on newMenu then still opens the panel, where the + would be. With no
// sessions this is all they have on the left, so it says what it is: "New session". Quiet (Theme.dim) as Inbox's empty mailbox,
// in the accent colour while its panel is open. `qs ipc call sessionsbar newMenu` opens or closes it, as a click does.
// Its + and name are as big as Ask Claude's robot and name at the bar's other end (SessionsAsk.qml), so the bar's two ends
// read as a pair: smaller, it looked like a footnote (#5238).
Rectangle {
    id: btn
    required property var bar             // SessionsBar
    readonly property bool labelled: bar.sessions.length === 0
    readonly property int pad: 9
    readonly property int iconW: 19   // as SessionsAsk's robot
    readonly property int labelGap: 7

    width: pad + iconW + (labelled ? labelGap + label.implicitWidth : 0) + pad
    radius: 6
    color: panel.visible ? Theme.sel : area.containsMouse ? Theme.hover : "transparent"

    Text {
        id: icon
        anchors { left: parent.left; leftMargin: btn.pad; verticalCenter: parent.verticalCenter }
        width: btn.iconW
        horizontalAlignment: Text.AlignHCenter
        text: Icons.g("plus")
        color: panel.visible ? Theme.accent : area.containsMouse ? Theme.text : Theme.dim
        font { family: Icons.family; pixelSize: btn.iconW }
    }
    Text {
        id: label
        visible: btn.labelled
        anchors { left: icon.right; leftMargin: btn.labelGap; verticalCenter: parent.verticalCenter }
        text: "New session"
        color: icon.color
        font { family: Theme.font; pixelSize: Theme.size.body }   // as Ask Claude's name
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        // The panel leaves the bar uncovered, so a second click here closes it. The card's centre over the button, in
        // the bar's (the screen's) coordinates
        onClicked: btn.toggle()
    }
    // In the bar's coordinates. Hidden, the Row no longer places it: its place is then the row's end
    function centre() {
        return btn.visible ? btn.mapToItem(btn.bar.contentItem, btn.width / 2, 0).x
                           : btn.parent.mapToItem(btn.bar.contentItem, btn.parent.width + btn.width / 2, 0).x
    }
    function toggle() {
        if (panel.visible) panel.close()
        else if (btn.bar.visible && BottomBar.sessions) panel.show(btn.centre())
    }
    IpcHandler {
        target: "sessionsbar"
        function newMenu(): void { btn.toggle() }
    }

    SessionsNewPanel {
        id: panel
        bar: btn.bar
    }
}
