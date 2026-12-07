import QtQuick
import Quickshell
import qs.kit

// The printer's camera: a still every couple of seconds while something shows it (wanted), through `nightforge camera`. A
// printer without one leaves source empty and is asked again only now and then. CameraView draws it.
Item {
    id: camera
    required property var store
    property bool wanted: false
    property string source: ""                  // the latest picture, a new address each time so that it is read again
    property real at: 0                         // when it came (ms)
    property real now: 0
    readonly property bool live: source !== "" && now - at < 10000
    readonly property string age: store.duration((now - at) / 1000) + " ago"     // for one that has stopped coming
    property bool none: false
    property int count: 0
    // In memory, and each window's own: a test window beside the user's doesn't write over it
    readonly property string file: (Quickshell.env("XDG_RUNTIME_DIR") || Quickshell.env("HOME") + "/.cache") + "/nightforge-camera-" + Quickshell.processId + ".jpg"

    // An old picture is never shown as the bed of now: it may have been empty then
    onWantedChanged: if (!wanted) source = ""
    function look() {
        now = Date.now()
        if (!cli.job) cli.run(["camera", file], (d, error) => {
            none = /has no camera/.test(error)
            if (error || !camera.wanted) return
            at = now = Date.now()
            source = "file://" + file + "?" + (++count)
        })
    }
    Timer { interval: camera.none ? 30000 : 2000; repeat: true; running: camera.wanted; triggeredOnStart: true; onTriggered: camera.look() }
    Component.onDestruction: Quickshell.execDetached(["rm", "-f", file])
    AppCli { id: cli; command: camera.store.command; failure: camera.store.failure }
}
