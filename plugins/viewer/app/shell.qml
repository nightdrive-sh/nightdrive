import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// Viewer, Nightdrive's PDF viewer: what opens a PDF from Files, Mail or a link once it is the PDF app (Settings › Apps ›
// Default apps). Each file has a window of its own (ViewerWindow.qml, #5452), as a PDF viewer's are: a second
// attachment opened from Mail opens beside the first instead of taking its place. All in one process, which ends with
// its last window. A file already open brings its window forward; a window with nothing open (or only what went wrong)
// takes the next file. `viewer FILE` raises the window by its title (bin/viewer), so each window's title is its file's
// name, made unique among them.
ShellRoot {
    id: app

    Places { id: places }
    readonly property var places: places

    property var windows: []
    // The window IPC means (ViewerIpc.qml) and `viewer` brings forward: the last one active, or given a file
    property var current: null
    function cur() {
        if (current && windows.indexOf(current) >= 0) return current
        return windows.length ? windows[windows.length - 1] : make()
    }

    function make() {
        const w = maker.createObject(app, { app: app })
        windows = windows.concat([w])
        current = w
        return w
    }
    // The file in its window: the one it is open in, else one showing nothing, else a new one. Its title comes back,
    // for bin/viewer to raise it. Read again in its own window (review): the file may have changed under the same path
    // (Mail writes two attachments of one name to the same file, a report is built again), and PDFium reads its pages
    // lazily from it; the window goes back to where it was (Places), as for any file opened again.
    function open(path) {
        const w = windows.find(x => x.path === path) || windows.find(x => x.idle) || make()
        w.open(path)
        current = w
        return w.title
    }

    // Each window's title: its file's name ("Viewer" with none), with " (2)" after it where an earlier window has the
    // same one (two "invoice.pdf" from two mails). name: the window's own, passed so the binding follows it
    function titleOf(w, name) {
        const base = name || "Viewer"
        const nameOf = x => (x === w ? name : x.path.slice(x.path.lastIndexOf("/") + 1)) || "Viewer"
        const i = windows.filter(x => nameOf(x) === base).indexOf(w)
        return i <= 0 ? base : base + " (" + (i + 1) + ")"
    }

    // A window closed: its place is kept, and the last one's quits (writing the places first)
    property bool leaving: false
    function closed(w) {
        if (leaving || windows.indexOf(w) < 0) return
        w.keepPlace()
        places.save()                       // on the disk at once, as when the last window went before #5452
        windows = windows.filter(x => x !== w)
        if (current === w) current = null
        if (!windows.length) { quit(); return }
        Qt.callLater(() => w.destroy())
    }
    function quit() {
        leaving = true
        for (const w of windows) w.keepPlace()
        places.save()
        Qt.quit()
    }

    ViewerIpc { app: app }
    // `viewer quit` and `restart` (the kit's app.sh) ask this first; there is nothing to save but the places
    IpcHandler { target: "leave"; function quit(): void { app.quit() } }

    // Over Quickshell's reload (an update, a change to the app) every window opens again on its file, page and zoom.
    // Before #5452 there was one window, kept as the list's only entry. A first start opens one window, with nothing.
    AppKeep {
        name: "viewer"
        state: ({ windows: app.windows.map(w => w.kept), sidebar: places.sidebar })
        onLoaded: kept => {
            if (kept && (kept.sidebar === true || kept.sidebar === false)) places.setSidebar(kept.sidebar)
            const list = !kept ? [] : Array.isArray(kept.windows) ? kept.windows : kept.path ? [kept] : []
            for (const k of list) {
                if (!k.path) continue
                const w = app.windows.find(x => x.idle && !x.path) || app.make()
                w.resume(k)
            }
            if (!app.windows.length) app.make()
        }
    }
    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}

    // Given as it opens (createObject): bound here, they came out undefined in the window (Tasks' TaskWindows)
    Component { id: maker; ViewerWindow {} }
}
