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
//
// A Shortcut {} isn't reached that way (#4311): its default context, Qt.WindowShortcut, fires only in
// QGuiApplication's focus window, and there is none. So under testwin the window's Shortcuts get Qt.ApplicationShortcut
// (as it opens, and again as its focus moves and every few seconds, for those a Loader brings later). The limit: two
// windows of one program with the same key enabled (Mail's and its message window's ⌘⇧C) are ambiguous to Qt, and
// neither fires; close the other window to test it.
Item {
    id: keys
    // The test window's name (TESTWIN-<pid>), empty outside testwin
    readonly property string testwin: Quickshell.env("NIGHTDRIVE_TESTWIN") || ""
    readonly property string dir: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/nightdrive/testwin"

    function hold() {
        if (!testwin || Window.active || Window.activeFocusItem || !Window.contentItem) return
        Window.contentItem.forceActiveFocus()
    }

    // Each Shortcut under o (an Item's children and resources, where a window's own Shortcut {} goes) to the program's
    // context. Duck-typed, as QML has no instanceof for Shortcut: it alone has sequences, context and activated.
    function widen(o, depth) {
        if (!o || depth > 200) return
        if (o.sequences !== undefined && o.context !== undefined && typeof o.activated === "function") {
            if (o.context !== Qt.ApplicationShortcut) o.context = Qt.ApplicationShortcut
            return
        }
        for (const list of [o.children, o.resources]) {
            // Some objects' lists can't be counted (a Quickshell type's: "List doesn't define a Count function"); the
            // throw ended the whole walk, so a window's Shortcuts past it got no keys under testwin (Studio's ⌘V, #5323)
            let n = 0
            try { n = list ? list.length : 0 } catch (e) { continue }
            for (let i = 0; i < n; i++) widen(list[i], depth + 1)
        }
    }
    function shortcuts() { if (testwin && Window.contentItem) widen(Window.contentItem, 0) }

    Window.onActiveFocusItemChanged: if (testwin) { Qt.callLater(hold); Qt.callLater(shortcuts) }
    Window.onActiveChanged: if (testwin) Qt.callLater(hold)
    Timer { interval: 2000; repeat: true; running: keys.testwin !== ""; onTriggered: keys.shortcuts() }
    Component.onCompleted: if (testwin) {
        Qt.callLater(hold)
        Qt.callLater(shortcuts)
        marker.setText(String(Quickshell.processId) + "\n")
    }

    // What a test reads of the window, and its keys pressed inside the program (kit/appkeys.py's offscreen runs, #5667)
    Loader { active: keys.testwin !== ""; source: "AppTestProbe.qml" }

    // testwin removes it as it closes the window (and an older testwin never reads it: its keys take the focus as before)
    FileView {
        id: marker
        path: keys.testwin ? keys.dir + "/" + keys.testwin + ".quiet" : ""
        printErrors: false
    }
}
