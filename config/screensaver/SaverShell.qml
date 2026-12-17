// The screensaver's windows, one per screen, the main one showing the face of the folder it was started from:
// screensaver/start runs `qs -p screensaver/<style>`, whose shell.qml loads this file. A face is the folder's
// <Style>Face.qml (clock: ClockFace.qml), the same file the lock loads after its idle time (greeter/LockSaver.qml): a screensaver window can't
// show over the session lock. Exits on any key or mouse movement.
// The face goes in through a Loader: if it fails to load, the screen is black and any input still ends it.
// With more screens than one, the face shows on the main one only (main-screen: the Displays window's Main display) and
// the others are black (#4062): one picture to look at, not the same one beside itself.
// A Claude session's test screen (nightdrive testwin, out of sight) gets none: it would cover the test windows there.
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

Scope {
    id: root
    readonly property int grace: 1000          // ms after start when input is ignored (the window opening sends a mouse event)
    // screensaver/rain → rain/RainFace.qml
    readonly property string style: Quickshell.shellDir.replace(/\/+$/, "").split("/").pop()
    readonly property string faceFile: Quickshell.shellDir + "/" + style[0].toUpperCase() + style.slice(1) + "Face.qml"

    property bool armed: false
    Timer { interval: root.grace; running: true; onTriggered: root.armed = true }

    function quit() { if (armed) Qt.quit() }

    // The screen with the face. Until main-screen has answered (a moment), none on a desk of several screens, so the face
    // doesn't jump from one to another; with one screen, at once. A name that is none of the screens (no answer, a
    // failed arrange): the first. A Claude session's test screen (HEADLESS-AGENT-*, out of sight) doesn't count.
    property string mainName: ""
    property bool mainRead: false
    Process {
        running: true
        command: [Quickshell.shellDir + "/../main-screen"]
        stdout: StdioCollector { onStreamFinished: { root.mainName = text.trim(); root.mainRead = true } }
    }
    Timer { interval: 2000; running: true; onTriggered: root.mainRead = true }   // one that never answers
    readonly property var shown: Quickshell.screens.filter(s => !s.name.startsWith("HEADLESS-AGENT-"))
    readonly property string faceScreen: shown.some(s => s.name === mainName) ? mainName
                                       : !mainRead && shown.length > 1 ? "" : shown.length ? shown[0].name : ""

    // Not on a test screen either: its black window there covered every test window, so each picture `nightdrive testwin`
    // took while the user was away came out black (#4897)
    Variants {
        model: root.shown
        PanelWindow {
            required property var modelData
            screen: modelData
            anchors { top: true; bottom: true; left: true; right: true }
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "nightdrive-" + root.style
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
            color: "#000000"

            Item {
                anchors.fill: parent
                focus: true
                Keys.onPressed: root.quit()

                Loader { anchors.fill: parent; active: modelData.name === root.faceScreen; source: root.faceFile }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    property point last: Qt.point(-1, -1)
                    // the first report only says where the pointer is (also when a notification over it goes away)
                    onPositionChanged: m => {
                        if (last.x >= 0 && (Math.abs(m.x - last.x) > 2 || Math.abs(m.y - last.y) > 2)) root.quit()
                        last = Qt.point(m.x, m.y)
                    }
                    onPressed: root.quit()
                    onWheel: root.quit()
                }
            }
        }
    }
}
