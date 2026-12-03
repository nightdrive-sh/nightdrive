import QtQuick
import Quickshell
import Quickshell.Io

// Keys into a test window without taking the user's (#4266). One in each of an app's windows: `AppTestKeys {}`.
//
// `nightdrive testwin keys` had to give a test window Hyprland's focus for its keys' moment (hypr/test-keys.lua, #4160):
// Qt gives a window's items the active focus only once the window is active, which on Wayland is the focused one. So
// each time a session typed into its test window, the window the user was in went inactive and active again: Tasks'
// border went grey and its message field lost the cursor for a frame, again and again while runs tested their keys.
//
// But Qt Quick lets an item take the active focus in a window that isn't active as long as none of the program's
// windows is (QQuickDeliveryAgent's windowHasFocus: no focus window at all counts as having it), and a test window
// never is one (agent-windows.lua keeps the focus off it as it maps). So here, only under testwin, the window's own
// focus chain is made active as it opens, and again whenever it has none (a window that was active once and isn't any
// more): Hyprland's send_shortcut then reaches the field or list that would have the keys, with no focus moved at all.
// The file NAME.quiet in testwin's folder tells testwin so, and its keys go that way (test-keys.lua's quiet).
Item {
    id: keys
    // The test window's name (TESTWIN-<pid>), empty outside testwin
    readonly property string testwin: Quickshell.env("NIGHTDRIVE_TESTWIN") || ""
    readonly property string dir: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/nightdrive/testwin"

    function hold() {
        if (!testwin || Window.active || Window.activeFocusItem || !Window.contentItem) return
        Window.contentItem.forceActiveFocus()
    }

    Window.onActiveFocusItemChanged: if (testwin) Qt.callLater(hold)
    Window.onActiveChanged: if (testwin) Qt.callLater(hold)
    Component.onCompleted: if (testwin) {
        Qt.callLater(hold)
        marker.setText(String(Quickshell.processId) + "\n")
    }

    // testwin removes it as it closes the window (and an older testwin never reads it: its keys take the focus as before)
    FileView {
        id: marker
        path: keys.testwin ? keys.dir + "/" + keys.testwin + ".quiet" : ""
        printErrors: false
    }
}
