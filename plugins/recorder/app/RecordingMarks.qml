import QtQuick

// Several recordings marked at once (#4128), as Files and Tasks mark theirs (plugins/tasks/app/Marks.qml): s (v) marks the
// picked one and steps down, ⇧↓ ⇧↑ (⇧J ⇧K) mark on the way, Ctrl-click marks one, ⇧-click the rows from the picked one
// to it, ⌘A all of them, Esc lets go. While any are marked, d and e act on them all (RecordingActions). Kept by name, so
// the list read again every few seconds keeps them; a recording gone (trashed, renamed elsewhere) loses its mark.
QtObject {
    id: root
    required property var store              // Store.qml: recordings, index, step()
    property var names: ({})                 // {recording's name: true}
    readonly property var recs: store.recordings.filter(r => names[r.name] === true)    // in the list's order
    readonly property int count: recs.length

    function has(r) { return !!r && names[r.name] === true }
    function set(r, on) {
        if (!r) return
        const m = Object.assign({}, names)
        if (on) m[r.name] = true; else delete m[r.name]
        names = m
    }
    function toggleAt(i) { const r = store.recordings[i]; set(r, !has(r)) }
    // s (v): the picked one marked or let go, then the next one picked, so s s s marks three in a row
    function toggle() { if (store.index >= 0) { toggleAt(store.index); store.step(1) } }
    // ⇧↓ ⇧↑: the row left and the one come to are both marked
    function markMove(d) {
        if (store.index < 0) { store.step(d); return }
        set(store.current, true); store.step(d); set(store.current, true)
    }
    // ⇧-click: the rows from the picked one to row i, in place of the marks before, or beside them (add: Ctrl+⇧-click)
    function markTo(i, add) {
        const a = Math.max(0, store.index)
        const m = add ? Object.assign({}, names) : {}
        for (let j = Math.min(a, i); j <= Math.max(a, i); j++) if (store.recordings[j]) m[store.recordings[j].name] = true
        names = m
    }
    function all() { const m = {}; for (const r of store.recordings) m[r.name] = true; names = m }
    function clear() { if (Object.keys(names).length) names = ({}) }

    // After a read: a mark on a recording no longer in the folder goes, so one of the same name made later isn't marked
    readonly property Connections pruner: Connections {
        target: root.store
        function onRecordingsChanged() {
            const m = {}
            let gone = false
            for (const n in root.names) { if (root.store.recordings.some(r => r.name === n)) m[n] = true; else gone = true }
            if (gone) root.names = m
        }
    }
}
