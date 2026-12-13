import QtQuick

// The list's keys' work for the main window (TaskKeys calls it through the window's functions of the same names,
// shell.qml, as a task's own window has its own): the picked row, moving in the list and the sidebar, and the menus
// a key opens over the page's task, the marked ones or the picked row, and the keys back from a field. Out of
// shell.qml to keep it small (#4159).
// What is picked (current, keys) stays the window's: the rows and the other parts bind to it.
QtObject {
    id: root
    required property var app           // the window: shown, current, keys, pane, sources, source, openTask, marks
    required property var look          // AppLook: pointedRow, rowIndex(), stepFrom(), topRow()
    required property var list          // TaskList: listView, filterShown, filterItem
    required property var page          // TaskPage: editNote(), dueItem, kindItem, askItem
    required property var dueMenu
    required property var duePanel
    required property var kindMenu
    required property var askMenu
    required property var keyRoot       // the item that takes the window's keys

    // The picked row stays on its task when the rows change (a sync, Claude's tools, a run's end): by its place alone, a
    // row come or gone above it moved the frame to the next task, and d, Ctrl+D or ⏎ acted on that one (#4766). A
    // task gone from the view leaves its place, at most the last row. at: the place it had
    function repick(id, at) {
        const shown = app.shown
        repicking = true
        const next = leftFor(id, at)
        // Its place first: one task may show twice, also inside another
        const i = next >= 0 ? next : !id || shown[at] && shown[at].id === id ? -1 : shown.findIndex(t => t.id === id)
        app.current = i >= 0 ? i : Math.min(at, shown.length - 1)
        notePicked()
        repicking = false
    }
    function notePicked() {
        const t = app.shown[app.current]
        app.pickedId = t ? t.id : ""
        if (!repicking) leaving = null          // picked by a key or a click: the rows' change is no longer the due's
    }

    // A due changed here (TaskEdits: the due menu and picker, Later, the page's due panel) doesn't take the list along
    // (#4939): repick above found the picked task again where it went (Upcoming's later day, Today's other time) and the
    // list scrolled after it, while moving today's tasks one by one wants to stay put. The picked row goes to the task
    // that takes the moved one's place (the next one in the old order that stays, else the one before) and the scroll
    // stays, as TaskList keeps contentY through a read. Only for the picked task; one that ends up where it was stays.
    // leaving: { ids: {id: its due before}, order: the shown ids then, to: the task picked instead, once known, since }
    property var leaving: null
    property bool repicking: false
    function dueLeaves(ts) {
        const p = app.shown[app.current]
        if (!p || !ts.some(t => t && t.id === p.id)) { leaving = null; return }
        const ids = {}
        for (const t of ts) if (t) ids[t.id] = t.due || ""
        leaving = { ids: ids, order: app.shown.map(t => t.id), to: "", since: Date.now() }
    }
    // The row to pick instead of id's, or -1 to go on as before
    function leftFor(id, at) {
        const l = leaving, shown = app.shown
        if (!l || !id || !(id in l.ids)) return -1
        // An edit that failed, or never read: no later rows change goes by it
        if (Date.now() - l.since > 15000) { leaving = null; return -1 }
        // A later repick in the same read (Reads' own, with the id it took before) goes to the same one
        if (l.to) { const j = shown.findIndex(t => t.id === l.to); return j }
        const now = shown.find(t => t.id === id)
        // Not yet read with its new due (a read begun before the edit), or still in its place: nothing to do yet
        if (shown[at] && shown[at].id === id) { if ((shown[at].due || "") !== l.ids[id]) leaving = null; return -1 }
        if (now && (now.due || "") === l.ids[id]) return -1
        const from = l.order.indexOf(id)
        const stays = k => !(l.order[k] in l.ids) && shown.some(t => t.id === l.order[k])
        let k = from + 1
        while (k < l.order.length && !stays(k)) k++
        if (k >= l.order.length) { k = from - 1; while (k >= 0 && !stays(k)) k-- }
        if (k < 0) { leaving = null; return -1 }
        l.to = l.order[k]
        return shown.findIndex(t => t.id === l.to)
    }
    function picked() { return app.keys ? app.shown[app.current] || null : null }
    // The first key shows a row picked but hidden (the search's first) where it is; the next ones move it
    // ↓ ↑ j k pick the task the pointer last moved onto, before going on from the picked one, even as the first key; with
    // neither, from the top row in sight (AppLook.stepFrom, #4155, #4156)
    function move(n) {
        const shown = app.shown
        if (!shown.length) return
        const pointed = look.pointedRow && look.rowIndex(list.listView, look.pointedRow) >= 0
        if (!app.keys && app.current >= 0 && !pointed) { app.keys = true; return }
        app.keys = true
        app.current = Math.max(0, Math.min(shown.length - 1, look.stepFrom(list.listView, app.current, n)))
    }
    function moveTo(i) { app.keys = true; app.current = Math.max(0, Math.min(app.shown.length - 1, i)) }
    // Tab as the arrows: the first one shows the list's picked row (with none, the top one in sight: #3881, #4156),
    // the next one goes to the sidebar; back in the list its row shows again
    function switchPane() {
        if (app.pane === "list" && !app.keys && app.shown.length) { showPicked(); return }
        if (app.pane === "side" || !app.sidebarShown) toList(); else app.pane = "side"
    }
    // From the sidebar to the list (Tab, → l ⏎ Esc), its picked row on show: the sidebar's j k open a view with none
    // picked (#4156), and → there left the keys in the list with no row to show them (#4265)
    function toList() {
        app.pane = "list"
        if (app.shown.length) showPicked()
    }
    function showPicked() {
        if (app.current < 0) app.current = Math.min(look.topRow(list.listView), app.shown.length - 1)
        app.keys = true
    }
    // More isn't a view: the keys pass over it (⏎ on nothing opens it: ⌘K finds every project)
    function sideMove(n) {
        const sources = app.sources
        let i = Math.max(0, Math.min(sources.length - 1, app.source + n))
        if (sources[i] && sources[i].kind === "more") i = i + n >= 0 && i + n < sources.length ? i + n : app.source
        app.pickSource(i)
    }

    // The tasks a menu's key acts on: the page's task, else the marked ones in the list (#3928), else t
    function targets(t) { return !app.openTask && app.marks.count ? app.marks.tasks : t ? [t] : [] }
    // Where such a menu opens: under the page's own button, else the picked row
    function anchor(item) { return (app.openTask ? item : list.listView.itemAtIndex(app.current)) || page }

    // e: the note as Markdown on the task's page (opened first from the list)
    function editNote(t) {
        if (!t) return
        if (app.openId !== t.id) app.open(t)
        Qt.callLater(page.editNote)
    }
    // w: the quick moves under the due (DueMenu) of the targets (#4098); ⇧W the whole panel
    function editDue(t) {
        const ts = targets(t)
        if (ts.length) dueMenu.open(anchor(page.dueItem), ts.length > 1 ? ts : ts[0])
    }
    function editDueAll(t) { if (t) duePanel.open(t) }
    // b: the type (KindMenu, #3898); f: show one type, where the list has its button (#5052)
    function pickKind(t) { kindMenu.pick(anchor(page.kindItem), targets(t)) }
    function pickKindFilter() { if (list.filterShown) kindMenu.pickFilter(list.filterItem) }
    function setKindFilter(k) { kindMenu.filter = ["bug", "feature", "idea"].indexOf(k) >= 0 ? k : ""; app.unpick() }
    // a: Ask's questions about the targets (AskMenu, #3918)
    function askAbout(t) {
        const ts = targets(t)
        if (ts.length) askMenu.open(anchor(page.askItem), ts)
    }

    // The field that has them lets go first: keyRoot taking the focus alone may leave a field inside it with it
    function keysBack() {
        const f = keyRoot.Window.activeFocusItem
        if (f && f !== keyRoot) f.focus = false
        keyRoot.forceActiveFocus()
    }
    // A key a field writing a message (the task's or the PM's) left unused comes up to keyRoot: an arrow at its
    // first or last line, Backspace in an empty one. Taken as the app's, it changed the task or the view under
    // the text (#4045). Only Esc leaves the field; ⌘ keys still work from it (⌘K, ⌘F …). Answers whether it was
    // such a key, now spent.
    function fieldKey(e) {
        const f = keyRoot.Window.activeFocusItem
        if (!f || f === keyRoot || f.readOnly !== false || typeof f.cursorPosition !== "number") return false
        if (e.key === Qt.Key_Escape) { keysBack(); e.accepted = true; return true }
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) return false
        e.accepted = true
        return true
    }
}
