import QtQuick

// Several notes picked at once in the list (#4127), as Files and Tasks mark theirs (plugins/tasks/app/Marks.qml): s (v) marks
// the picked note and steps down, ⇧↓ ⇧↑ (⇧J ⇧K) mark on the way, Ctrl-click marks one, ⇧-click the notes from the
// picked one to it (⌘⇧-click beside the marks before), ⌘A all of them, Esc lets go. While any are marked, d, m and x
// act on them all (Batch.qml). The marks are the list's: a note that leaves it (another folder or tag picked, a
// search, a move) leaves them too.
QtObject {
    id: root
    required property QtObject store
    required property var step          // the window's step(d): the next note shown, the one left saved
    property var ids: ({})              // {note id: true}
    readonly property var notes: store.shown.filter(n => ids[n.id] === true)     // in the list's order
    readonly property int count: notes.length

    function has(n) { return !!n && ids[n.id] === true }
    function set(n, on) {
        if (!n) return
        const m = Object.assign({}, ids)
        if (on) m[n.id] = true; else delete m[n.id]
        ids = m
    }
    function toggleAt(i) { const n = store.shown[i]; set(n, !has(n)) }
    // s (v): the picked note marked or let go, then the next one picked, so s s s marks three in a row
    function toggle() {
        if (store.index < 0) return
        toggleAt(store.index)
        step(1)
    }
    // ⇧↓ ⇧↑: the note left and the one come to are both marked
    function markMove(d) {
        if (store.index < 0) return
        set(store.shown[store.index], true)
        step(d)
        set(store.shown[store.index], true)
    }
    // ⇧-click: the notes from the picked one to row i, in place of the marks before, or beside them (add: ⌘⇧-click)
    function markTo(i, add) {
        const a = Math.max(0, Math.min(store.index, store.shown.length - 1))
        const m = add ? Object.assign({}, ids) : {}
        for (let j = Math.min(a, i); j <= Math.max(a, i); j++) if (store.shown[j]) m[store.shown[j].id] = true
        ids = m
    }
    function all() { const m = {}; for (const n of store.shown) m[n.id] = true; ids = m }
    function clear() { if (Object.keys(ids).length) ids = ({}) }
    // A mark on a note no longer in the list goes, so it doesn't come back marked with the folder picked again
    readonly property Connections pruner: Connections {
        target: root.store
        function onShownChanged() {
            const m = {}
            let gone = false
            for (const id in root.ids) { if (root.store.shown.some(n => n.id === id)) m[id] = true; else gone = true }
            if (gone) root.ids = m
        }
    }
}
