import QtQuick
import Quickshell
import qs.kit
import "Rows.js" as Rows

// Where Settings is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the page, the rows opened
// into pages of their own inside it, the picked row, a view's area or screen, the search and the scroll. After the user
// closed the window only the page stays. It changes no setting: a row is picked, a page opened, and nothing else. What is
// gone leaves the page it was in.
Scope {
    id: root
    required property var win             // shell.qml's window
    required property var model           // Pages
    required property var controls        // the page's (Moved)
    required property var search
    required property var keys            // the window's AppKeys
    required property var list
    required property var walls
    readonly property int patience: 5000  // for the rows a page reads as it opens (networks, apps)

    function close() { place.close() }
    function leave() { place.leave() }

    KeepScroll {
        id: scroll
        view: root.win.grid ? root.walls : root.list
        ids: root.win.shown.map(r => r.id)
        of: root.win.page + "/" + root.win.trail.map(r => r.id).join("/") + "/" + root.search.text
    }

    property var kept: null
    property var trail: []                // the rows still to open
    AppPlace {
        id: place
        name: "settings"
        wait: true
        rest: ({ page: root.win.page, sidebar: root.keys.sidebarChoice })
        state: {
            const w = root.win, r = w.shown[w.index]
            return {
                page: w.page, trail: w.trail.map(r => r.id), row: r ? r.id : w.lost, view: w.view ? w.view.at : "",
                search: root.search.text, scroll: w.view ? null : scroll.place, sidebar: root.keys.sidebarChoice
            }
        }
        onLoaded: k => {
            if (k && k.sidebar === false) root.keys.sidebarChoice = false
            if (!k || !k.page || root.win.wanted) { done(); return }        // asked for a page already (`settings NAME`)
            root.kept = k
            root.trail = k.trail || []
            root.win.page = k.page        // before the pages are read, or the first one shows for a moment
            root.begin()
        }
    }
    // Asked for something else, or the user went on before it was back: that is where they are
    function drop() { if (kept) { kept = null; place.done() } }

    property bool begun: false
    property bool stepping: false
    function begin() {
        if (!kept || begun || !model.pages.length) return
        begun = true
        waiting.start()
        if (!model.page(kept.page)) { drop(); return }        // Pages' own first one shows
        stepping = true
        win.place(kept.page, trail.length || kept.search ? "" : kept.row)
        stepping = false
        step()
    }
    // The row picked here so far: another one is the user's own pick. None while the kept one is still to come (a network),
    // which the window then picks by itself
    property var on: ""
    function stands() { const r = win.shown[win.index]; return r ? r.id : "" }
    Connections {
        target: root.model
        function onLoaded() { Qt.callLater(root.begin) }
    }
    Connections {
        target: root.win
        enabled: root.kept !== null && root.begun && !root.stepping
        function onPageChanged() { root.drop() }
        function onTrailChanged() { root.drop() }
        function onShownChanged() { Qt.callLater(root.step) }
        function onIndexChanged() { if (root.win.index >= 0 && root.on !== "" && [root.on, root.kept.row].indexOf(root.stands()) < 0) root.drop() }
    }
    Connections { target: root.search; enabled: root.kept !== null && root.begun && !root.stepping; function onTextChanged() { root.drop() } }
    onControlsChanged: Qt.callLater(step)
    Timer { id: waiting; interval: root.patience; onTriggered: root.finish() }

    // Into the next page inside the page, as its row comes. The rows of the last are what the pick and the scroll wait for
    function step() {
        if (!kept || !begun || stepping) return
        stepping = true
        while (trail.length) {
            const row = win.shown.find(r => r.id === trail[0]), control = row ? Rows.control(row, controls) : null
            if (!control || ["page", "grid", "view"].indexOf(control.kind) < 0) break
            trail = trail.slice(1)
            win.enter(row, trail.length ? "" : kept.view)
        }
        stepping = false
        on = win.index < 0 ? null : stands()
        if (!trail.length && (win.view || kept.search || !kept.row || Rows.find(win.shown, kept.row) >= 0)) finish()
    }
    function finish() {
        const k = kept
        if (!k) return
        kept = null
        waiting.stop()
        const there = !trail.length
        if (there && k.search) search.text = k.search
        // The rows of a page just entered, or of the search, are there once its own first pick is made
        Qt.callLater(() => {
            if (there && !win.view) {
                const i = k.row ? Rows.find(win.shown, k.row) : -1
                if (i >= 0) win.pick(i)
                scroll.resume(k.scroll)
            }
            place.done()
        })
    }
}
