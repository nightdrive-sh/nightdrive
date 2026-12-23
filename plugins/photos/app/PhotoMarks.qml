import QtQuick

// The marked photos, by their paths: s, ⇧↑ ⇧↓, ⌘A, a click with ⌘ or ⇧. What the keys, the header and a drag then act
// on. In the shape AppKeys' marking asks for
QtObject {
    id: root
    required property var grid
    property var set: ({})                  // file → true
    readonly property int count: Object.keys(set).length
    property string anchor                  // where a ⇧ click's stretch begins

    function has(file) { return set[file] === true }
    function rows() { return count ? grid.photos.filter(p => has(p.file)) : [] }
    function put(files, on) {
        const s = Object.assign({}, set)
        for (const f of files) if (on) s[f] = true; else delete s[f]
        set = s
    }
    function mark(i, on) { if (grid.photos[i]) put([grid.photos[i].file], on) }
    function toggle(i) { const p = grid.photos[i]; if (p) { anchor = p.file; put([p.file], !has(p.file)) } }
    function all() { put(grid.photos.map(p => p.file), true) }
    function clear() { if (count) set = ({}); anchor = "" }
    // From the last one clicked, else the picked one, to i
    function stretch(i) {
        const from = grid.lay.at.get(anchor || grid.file)
        if (from === undefined) return toggle(i)
        if (!anchor) anchor = grid.file
        put(grid.photos.slice(Math.min(from, i), Math.max(from, i) + 1).map(p => p.file), true)
    }
    // Other photos came: a mark goes with its photo, moved or not
    function keep() {
        if (!count) return
        const s = {}
        for (const f in set) { const now = grid.nowOf(f); if (grid.lay.at.has(now)) s[now] = true }
        set = s
    }
    readonly property var keys: ({ count: count, rows: () => rows(), toggle: i => toggle(i), set: (i, on) => mark(i, on),
                                   all: () => all(), clear: () => clear() })
}
