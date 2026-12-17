import QtQuick

// Several tasks picked at once in the list (#3928), as Files marks files (plugins/files/app/FilesWindow.qml): s marks
// the picked row and steps down, ⇧↓ ⇧↑ (⇧J ⇧K) mark on the way, Ctrl-click marks one, ⇧-click the rows from the anchor
// to it (⌘⇧-click beside the marks before), ⌘A all of them, Esc lets go. While any are marked, a asks about them all
// (AskMenu), ⇧⏎ starts them all (TaskRuns.startAll, #5089), Ctrl+D marks them done (or opens them again, when all are done), d moves them to the trash, w gives them a
// due (TaskEdits.each, setDueAll: #4098) and x cuts them (CutTasks, #4125).
// The marks are the view's: another view, or a read where a task has left it, drops them.
QtObject {
    id: root
    required property var app           // the window: shown, current, move(), moveTo(), keys
    property var ids: ({})              // {task id: true}
    readonly property var tasks: app.shown.filter(t => ids[t.id] === true)    // in the list's order
    readonly property int count: tasks.length

    function has(t) { return !!t && ids[t.id] === true }
    function set(t, on) {
        if (!t) return
        const m = Object.assign({}, ids)
        if (on) m[t.id] = true; else delete m[t.id]
        ids = m
    }
    function toggleAt(i) { const t = app.shown[i]; set(t, !has(t)) }
    // s: the picked row marked or let go, then the next one picked, so s s s marks three in a row
    function toggle() {
        if (!app.keys) { app.move(1); return }      // the first key shows the picked row, as the arrows' does
        toggleAt(app.current); app.move(1)
    }
    // ⇧↓ ⇧↑: the row left and the one come to are both marked
    function markMove(d) {
        if (!app.keys) { app.move(d); return }
        set(app.shown[app.current], true); app.move(d); set(app.shown[app.current], true)
    }
    // ⇧-click: the rows from the anchor (the row picked last by a click or the keys) to row i, in place of the marks
    // before, or beside them (add: ⌘⇧-click), as Files and Finder do
    function markTo(i, add) {
        // With none picked yet (a view just shown, #4156) the clicked row alone; so too while searching, which picks
        // row 0 without the keys (#4767)
        const a = !app.keys || app.current < 0 ? i : Math.min(app.current, app.shown.length - 1)
        const m = add ? Object.assign({}, ids) : {}
        for (let j = Math.min(a, i); j <= Math.max(a, i); j++) if (app.shown[j]) m[app.shown[j].id] = true
        ids = m
    }
    function all() { const m = {}; for (const t of app.shown) m[t.id] = true; ids = m }
    function clear() { if (Object.keys(ids).length) ids = ({}) }
    // Only these let go (ts: tasks), the marks made meanwhile stay (an ask's answer, #4767)
    function drop(ts) {
        const m = Object.assign({}, ids)
        for (const t of ts) delete m[t.id]
        ids = m
    }
    // After a read: a mark on a task no longer in the view goes (done in Today, trashed, moved away)
    function prune() {
        const m = {}
        let gone = false
        for (const id in ids) { if (app.shown.some(t => t.id === id)) m[id] = true; else gone = true }
        if (gone) ids = m
    }
}
