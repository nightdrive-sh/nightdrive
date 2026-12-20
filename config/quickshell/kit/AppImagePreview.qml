import QtQuick
import Quickshell
import Quickshell.Wayland
import qs

// The pictures a text names, big (#3893, Jari): a click on a thumbnail (AppFileRefs) opens it over the whole screen, as
// Files' big preview does (QuickLook.qml: a layer, not a window, so no Hyprland rule and the keyboard while it is open),
// not only over Tasks' window, where a small window made it small. ← → (or h l) go through that text's pictures, Esc,
// Space or a click beside the picture closes it, and the window under it gets the keys back. Never larger than the
// picture itself. AppFileRefs makes it only while it shows (a LazyLoader), so a reply with pictures costs no window.
PanelWindow {
    id: root
    required property var c
    property var files: []              // [{ path, name }]
    property int index: 0
    signal dismissed()          // not "closed": the window has a signal of that name

    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "nightdrive-tasks-preview"
    // None in `nightdrive testwin`: Hyprland gives a layer the keyboard on whichever screen it is, the test screen
    // too, and the user's keys went to one nobody saw (#4261). testwin keys then reach the app's window instead.
    WlrLayershell.keyboardFocus: Quickshell.env("NIGHTDRIVE_TESTWIN") ? WlrKeyboardFocus.None
                                                                    : WlrKeyboardFocus.Exclusive

    // win: the caller's window (its QsWindow.window), whose screen it opens on (#5523). Without it a layer goes to the
    // first screen: another monitor than the app's, and under `nightdrive testwin` the user's own desk.
    function open(list, i, win) {
        if (win && win.screen) screen = win.screen
        files = list
        index = Math.max(0, Math.min(list.length - 1, i))
        Qt.callLater(() => keys.forceActiveFocus())
    }
    function step(n) { if (files.length) index = (index + n + files.length) % files.length }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.85) }
    // A click beside the picture closes it; on the picture it stays
    MouseArea { anchors.fill: parent; onClicked: root.dismissed() }
    Image {
        id: pic
        autoTransform: true      // a phone's photo stored on its side shows upright (#4259)
        anchors.centerIn: parent
        width: Math.min(parent.width * 0.92, implicitWidth); height: Math.min(parent.height * 0.88, implicitHeight)
        // each part encoded: a # or ? in a name cut the address, a %41 in it read as A (#4775)
        source: root.files.length ? "file://" + root.files[root.index].path.split("/").map(encodeURIComponent).join("/") : ""
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        MouseArea { anchors.centerIn: parent; width: pic.paintedWidth; height: pic.paintedHeight }
    }
    // Its name, and where it is among them
    Text {
        textFormat: Text.PlainText
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 24
        text: !root.files.length ? "" : root.files[root.index].name
              + (root.files.length > 1 ? "    " + (root.index + 1) + " / " + root.files.length + "    ← →" : "") + "    Esc"
        font.family: root.c.font; font.pixelSize: Theme.size.text
        color: root.c.dim
    }
    Item {
        id: keys
        focus: true
        Keys.onPressed: e => {
            if (e.key === Qt.Key_Escape || e.key === Qt.Key_Space) root.dismissed()
            else if (e.key === Qt.Key_Left || e.text === "h" || e.key === Qt.Key_Up) root.step(-1)
            else if (e.key === Qt.Key_Right || e.text === "l" || e.key === Qt.Key_Down) root.step(1)
            e.accepted = true
        }
    }
}
