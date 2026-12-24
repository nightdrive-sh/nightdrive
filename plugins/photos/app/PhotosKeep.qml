import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// Where Photos is, kept over a restart, an update and a crash (the kit's AppPlace, #5906), and over Quickshell's reload on
// save: the view, the photo picked, whether it is open, and the scroll, by the photo at the page's top. After the user
// closed the window only the view stays, at its top. The photos' size and the unfolded folders are Place.qml's, which
// have always stayed. The window puts it back as the view's photos come (shell.qml's going).
Scope {
    id: root
    required property var win               // shell.qml's window
    required property var grid
    required property var viewer
    required property var store
    readonly property bool live: place.live

    signal saving()                         // on the way out: Place.qml's last word
    function close() { place.close(); saving(); Qt.quit() }      // the user's own
    function leave() { place.leave(); saving(); Qt.quit() }
    function done() { place.done() }
    IpcHandler { target: "leave"; function quit(): void { root.leave() } }      // `photos restart` (kit/app.sh)

    AppPlace {
        id: place
        name: "photos"
        wait: true
        rest: ({ view: root.win.view })
        state: ({ view: root.win.view, y: root.grid.contentY, top: root.grid.atTop, file: root.grid.file, open: root.viewer.open })
        onLoaded: k => {
            const w = root.win
            w.going = k ? { y: k.y || 0, top: k.top || null, file: k.file || "", open: !!k.open } : {}
            if (k && k.view) { w.view = k.view; root.store.open(k.view) }
            else if (root.store.ready) w.arrived("")
        }
    }
}
