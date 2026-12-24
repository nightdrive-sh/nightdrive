import QtQuick
import Quickshell
import qs.kit

// Where Today is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the view of the sidebar, the
// row picked and the scroll. After the user closed the window only the view stays. The day is read first: a row that has
// left it leaves the view's first, and a part that isn't there any more leaves Overview.
Scope {
    id: root
    required property QtObject store
    required property Item list             // ReviewList
    readonly property bool live: place.live
    property var kept: null

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll {
        id: scroll
        view: root.list.view
        // A part's rows; Overview's cards have none, and go by the distance from the top
        ids: root.store.view === "all" ? null : root.store.rowData.map(r => r.section + " " + r.title)
        of: root.store.view
    }
    AppPlace {
        id: place
        name: "today"
        wait: true
        rest: ({ view: root.store.view })
        state: {
            const r = root.store.rowData[root.store.index]
            return { view: root.store.view, row: r ? { section: r.section, title: r.title } : null, scroll: scroll.place }
        }
        onLoaded: k => {
            if (!k) { place.done(); return }
            root.kept = k
            if (root.store.sections.some(s => s.key === k.view)) root.store.view = k.view
            root.putBack()
        }
    }
    Connections { target: root.store; function onBuilt() { root.putBack() } }
    // Another view asked for before the day was read (`today mail`, a click): that is where the window is
    Connections { target: root.store; function onViewChanged() { if (root.kept && root.store.view !== root.kept.view) root.drop() } }
    function drop() { kept = null; place.done() }

    function putBack() {
        const k = kept, s = store
        if (!k || !s.data || !s.data.sources) return        // an Item's own `data` until the day is read
        kept = null
        if (s.view !== "all" && !s.shown.some(x => x.key === s.view)) s.view = "all"
        else if (k.row) {
            const i = s.rowData.findIndex((r, n) => r.section === k.row.section && r.title === k.row.title && s.selectable(n))
            if (i >= 0) s.index = i
            scroll.resume(k.scroll)
        }
        place.done()
    }
}
