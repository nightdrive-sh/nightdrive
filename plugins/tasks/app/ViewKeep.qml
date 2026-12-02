import QtQuick
import Quickshell

// What the window shows survives Quickshell's reload on save (#4011). A change to Tasks' QML, or a task landed in dev
// (Vie deviin) that touches it, reloads the window, which then opened on Needs you and lost the task that was open.
// Kept here: History's places (where the window is, with its back and forward), the picked row, the narrow page's pane
// (the note or Claude), the window, the PM column and the sidebar as shown or hidden, the type filter, and what is
// written in the page's and the PM's fields. A PersistentProperties lives as long as the process: a first start opens
// as before.
// Text, not arrays: a JS value can't move to the reloaded config's engine (Notifs.qml)
Scope {
    id: keep
    required property var app           // shell.qml's window
    required property var history
    required property var page          // TaskPage
    required property var pm            // PmPane

    // Nothing is written until the first read has put the kept view back: the new window's own first values (no
    // task open, the page's pane reset) would replace the old ones before they are read
    property bool live: false
    // The window shown or hidden, written from the store's load on: before it, the new window's own first show
    property bool watching: false

    PersistentProperties {
        id: kept
        reloadableId: "tasksView"
        property string places: ""      // History's places as JSON; "": none kept (a first start)
        property int at: -1
        property int current: -1
        property bool keys: false
        property int pane: 0
        property string pmChoice: ""    // the window's null, true, false as "", "on", "off"
        property string sidebarChoice: ""
        property string kindFilter: ""
        property string draft: ""
        property string pmDraft: ""
        property bool hidden: false
        // A window closed (hidden, shell.qml) stays so: the reloaded one would show on the desktop by itself
        onLoaded: { if (hidden) keep.app.visible = false; keep.watching = true }
    }

    function choice(v) { return v === null || v === undefined ? "" : v ? "on" : "off" }
    function unchoice(s) { return s === "" ? null : s === "on" }

    function savePlaces() {
        if (!live) return
        kept.places = JSON.stringify(history.places)
        kept.at = history.at
    }
    Connections {
        target: keep.app
        function onVisibleChanged() { if (keep.watching) kept.hidden = !keep.app.visible }
        function onPmChoiceChanged() { if (keep.live) kept.pmChoice = keep.choice(keep.app.pmChoice) }
        function onSidebarChoiceChanged() { if (keep.live) kept.sidebarChoice = keep.choice(keep.app.sidebarChoice) }
        function onKindFilterChanged() { if (keep.live) kept.kindFilter = keep.app.kindFilter }
        function onCurrentChanged() { if (keep.live) kept.current = keep.app.current }
        function onKeysChanged() { if (keep.live) kept.keys = keep.app.keys }
    }
    Connections {
        target: keep.page
        function onPaneChanged() { if (keep.live) kept.pane = keep.page.pane }
        function onDraftChanged() { if (keep.live) kept.draft = keep.page.draft }
    }
    Connections {
        target: keep.pm
        function onDraftChanged() { if (keep.live) kept.pmDraft = keep.pm.draft }
    }

    // shell.qml's first read: the kept view put back, true when there was one to go to (else the window picks its
    // own, Needs you or Today, as on a first start)
    function restore() {
        // Read before anything is set: opening the task resets the page's pane
        const k = { at: kept.at, current: kept.current, keys: kept.keys, pane: kept.pane, pmChoice: kept.pmChoice,
                    sidebarChoice: kept.sidebarChoice, kindFilter: kept.kindFilter, draft: kept.draft, pmDraft: kept.pmDraft }
        let places = []
        try { places = kept.places ? JSON.parse(kept.places) : [] } catch (e) { places = [] }
        const p = places[k.at]
        app.pmChoice = unchoice(k.pmChoice)
        app.sidebarChoice = unchoice(k.sidebarChoice)
        page.draft = k.draft
        pm.draft = k.pmDraft
        let back = false
        if (p && history.exists(p)) {
            history.places = places
            history.at = k.at
            history.go(p)
            // After the view: picking one sets the filter's row back to the first
            app.setKindFilter(k.kindFilter)
            app.current = Math.min(k.current, app.shown.length - 1)      // -1: none picked (#4156)
            app.keys = k.keys
            page.pane = k.pane
            back = true
        }
        live = true
        // What was put back is kept again as it is now
        savePlaces()
        kept.current = app.current; kept.keys = app.keys; kept.pane = page.pane
        kept.pmChoice = choice(app.pmChoice); kept.sidebarChoice = choice(app.sidebarChoice); kept.kindFilter = app.kindFilter
        return back
    }
}
