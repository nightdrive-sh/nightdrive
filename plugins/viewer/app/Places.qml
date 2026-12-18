import QtQuick
import Quickshell
import Quickshell.Io

// Where each PDF was left (#5448): its page and how far down it, and its zoom (a fit, or one of its own), for the last
// KEEP files opened, so one opened again comes back there. Keyed by the path: a file moved is a new one, and a temporary
// one (Mail's attachment) is simply forgotten once newer ones push it out. The two-sided choice of a print is kept here
// too, and whether the sidebar shows once ⌘B or its button chose (#5458; null until then: by the window's width). One
// machine's place, not a setting: ~/.local/state, not the shared settings.
//   recall(path) → { page, y, fit, own } or null; remember(path, place); duplex, setDuplex(on); sidebar, setSidebar(on)
QtObject {
    id: root
    readonly property int keep: 50
    property string dir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/nightdrive"
    property var files: ({})            // path → { page, y, fit, own, at }
    property bool duplex: false
    property var sidebar: null          // true, false, or null: not chosen

    readonly property FileView file: FileView {
        path: root.dir + "/viewer.json"
        blockLoading: true                  // read before the first file opens, so it comes back where it was
        blockWrites: true                   // the last write, on quitting, is on the disk before the process ends
        atomicWrites: true                  // one cut short leaves the old file, not a half one that reads as none
        printErrors: false                  // none on a first start
    }
    Component.onCompleted: {
        try {
            const d = JSON.parse(file.text())
            if (d.files && typeof d.files === "object") files = d.files
            duplex = d.duplex === true
            if (d.sidebar === true || d.sidebar === false) sidebar = d.sidebar
        } catch (e) {}
    }

    function recall(path) {
        const p = path && files[path]
        return p && p.page >= 0 ? p : null
    }
    function remember(path, place) {
        if (!path) return
        const was = files[path]
        if (was && was.page === place.page && was.y === place.y && was.fit === place.fit && was.own === place.own) return
        const next = Object.assign({}, files)
        next[path] = Object.assign({}, place, { at: Date.now() })
        // The newest KEEP stay
        const all = Object.keys(next).sort((a, b) => (next[b].at || 0) - (next[a].at || 0))
        for (const k of all.slice(keep)) delete next[k]
        files = next
        saver.restart()
    }
    // Opened again without moving: its place stays, but it counts as one of the newest (the last KEEP are by opening)
    function touch(path) {
        if (!files[path]) return
        const next = Object.assign({}, files)
        next[path] = Object.assign({}, files[path], { at: Date.now() })
        files = next
        saver.restart()
    }
    function setDuplex(on) { duplex = on; saver.restart() }
    function setSidebar(on) { if (sidebar !== on) { sidebar = on; saver.restart() } }

    // Scrolling changes the place many times a second: written once it rests, and at once when the window goes
    readonly property Timer saver: Timer { interval: 800; onTriggered: root.save() }
    function save() {
        saver.stop()
        file.setText(JSON.stringify({ files: files, duplex: duplex, sidebar: sidebar }) + "\n")
    }
}
