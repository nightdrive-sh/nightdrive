import QtQuick
import Quickshell
import qs.kit

// Where Disk Usage is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the place, the folder open
// in it, the picked entry, the scroll and the sidebar as shown. After the user closed the window only the place stays, at
// its top. It opens on the place's last scan as ever; a place that is gone (a disk taken out, a folder removed) leaves
// Home, and a folder that is gone the one it was in.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var list            // the folder's ListView
    readonly property int patience: 4000  // for the places to be read, before Home opens in any case

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll {
        id: scroll
        view: root.list
        ids: root.win.rows.map(r => r.k + r.n)
        of: root.win.placePath + "/" + root.win.trail.slice(1).map(n => n.n).join("/")
    }

    property var kept: null
    property var names: []                // the folders still to go down
    AppPlace {
        id: place
        name: "disk-usage"
        wait: true
        rest: ({ place: root.win.placePath })
        state: {
            const w = root.win, r = w.rows[w.current]
            return { place: w.placePath, folders: w.trail.slice(1).map(n => n.n), entry: r ? r.k + r.n : "", scroll: scroll.place, sidebar: w.sidebarChoice }
        }
        onLoaded: k => {
            if (k && typeof k.sidebar === "boolean") root.win.sidebarChoice = k.sidebar
            if (root.win.placePath) { done(); return }        // asked for already (`disk-usage PATH`)
            if (!k || !k.place) { root.home(); done(); return }
            root.kept = k
            root.names = k.folders || []
            root.placesRead()
        }
    }
    function home() { win.openPlace({ name: "Home", path: Quickshell.env("HOME"), glyph: "house" }) }

    // The user, or `disk-usage PATH`, opened another place or folder before it was back: that is where they are
    function drop() { looking = false; if (kept) { kept = null; place.done() } }
    Connections {
        target: root.win
        enabled: root.kept !== null && !root.walking
        function onPlacePathChanged() { if (root.win.placePath !== root.kept.place) root.drop() }
        function onCurrentChanged() { if (root.win.current > 0) root.drop() }
        function onTrailChanged() { if (root.looking) root.drop() }
    }
    // A closer look stopped (Esc) or failed: here is as far as it goes
    Connections {
        target: root.win.scanner
        enabled: root.looking
        function onBusyChanged() { if (!root.win.scanner.busy) Qt.callLater(() => { if (root.looking) root.drop() }) }
    }

    function placesRead() {
        const places = win.scanner.places
        if (!kept || win.placePath || !places.length) return
        const p = places.find(x => x.path === kept.place)
        if (p) win.openPlace(p)
        else { drop(); home() }
    }
    Timer { interval: root.patience; running: root.kept !== null && !root.win.placePath; onTriggered: { root.drop(); root.home() } }

    // Down to the folder, once the place's scan has come (show). One that the scan folded away is looked for by a closer
    // look at the folder it is in, as opening that does, and comes here again with it
    property bool walking: false
    property bool looking: false
    function walk() {
        const w = win, k = kept
        if (!k || !w.scan || w.placePath !== k.place) return
        walking = true
        const ended = go(w)
        looking = !ended
        if (ended) {
            kept = null
            w.current = Math.max(0, w.rows.findIndex(r => r.k + r.n === k.entry))
            if (!names.length) Qt.callLater(() => { scroll.resume(k.scroll); place.done() })
            else place.done()
        }
        walking = false
    }
    function go(w) {
        while (names.length) {
            const next = w.rows.find(r => r.k === "d" && r.n === names[0])
            if (!next) return !w.lookCloser()
            w.trail = w.trail.concat([next])
            names = names.slice(1)
        }
        return !w.lookCloser()
    }
}
