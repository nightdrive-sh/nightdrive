import QtQuick

// Several prints marked at once (#4585), as Recorder marks its recordings (plugins/recorder/app/RecordingMarks.qml): s
// marks the picked one and steps down, ⇧↓ ⇧↑ (⇧J ⇧K) mark on the way, Ctrl-click marks one, ⇧-click the rows from the
// picked one to it, ⌘A all on show, Esc lets go. While any are marked, p prints them together and d throws them away. A
// search keeps the marks, so prints found by different words can go on one plate.
QtObject {
    id: root
    required property var store             // Store.qml: prints, shown, index, pickAt()
    property var ids: ({})                  // { a print's id: true }
    readonly property var prints: store.prints.filter(p => ids[p.id] === true)      // in the library's order; one gone isn't there
    readonly property int count: prints.length

    // A group's row (#5455) stands for its parts: marked when they all are, and marking it marks them
    function idsOf(p) { return !p ? [] : p.kind === "group" ? p.parts.map(x => x.id) : [p.id] }
    function flat(rows) { return rows.reduce((a, p) => a.concat(idsOf(p)), []) }
    function has(p) { const list = idsOf(p); return list.length > 0 && list.every(id => ids[id] === true) }
    function set(p, on) {
        if (!p) return
        const m = Object.assign({}, ids)
        for (const id of idsOf(p)) { if (on) m[id] = true; else delete m[id] }
        ids = m
    }
    function only(list) { const m = {}; for (const id of list) m[id] = true; ids = m }
    function toggleAt(i) { const p = store.shown[i]; set(p, !has(p)) }
    function toggle() { if (store.index >= 0) { toggleAt(store.index); store.pickAt(store.index + 1) } }
    function markMove(d) {
        if (store.index < 0) { store.pickAt(0); return }
        set(store.current, true); store.pickAt(store.index + d); set(store.current, true)
    }
    function markTo(i, add) {
        const a = Math.max(0, store.index)
        only((add ? Object.keys(ids) : []).concat(flat(store.shown.slice(Math.min(a, i), Math.max(a, i) + 1))))
    }
    function all() { only(Object.keys(ids).concat(flat(store.shown))) }
    function clear() { if (Object.keys(ids).length) ids = ({}) }
}
