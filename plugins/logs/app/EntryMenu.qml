import QtQuick
import qs.kit

// A right click on an entry (#4433): the kit's AppMenu at the pointer, as Files' and Mail's. On a marked row it is for
// the marks; on another it picks that row alone (the marks let go), as Finder does. Each row runs the same function as
// its key in shell.qml (Inspect with Claude ⇧C, Copy c), so there is no second way to do a thing. The Menu key and ⇧F10
// open it under the picked row. Esc or a click outside closes it and the keys go back to the list.
Item {
    id: root
    required property var app       // the window: its look, logStore and actions (inspect, toClaude, copy)
    readonly property alias shown: menu.shown

    // row: the EntryRow clicked, index its place in the store's shown, pos the click in its coordinates
    function at(row, index, pos) {
        const s = app.logStore
        if (s.marks[s.nAt(index)] !== true) s.clearMarks()
        s.following = false
        s.pick(index)
        show(row, pos)
    }
    function atCurrent(view) {
        const s = app.logStore
        const i = s.index >= 0 ? s.index : s.chosen()[0]     // under the picked row, else the first marked
        if (i === undefined) return
        s.pick(i)
        view.positionViewAtIndex(i, ListView.Contain)
        const row = view.itemAtIndex(i)
        if (row) show(row, Qt.point(40, row.height))
    }

    function show(item, pos) {
        const n = app.logStore.chosen().length
        if (!n) return
        spot.parent = item
        spot.x = pos.x - 24                  // AppMenu shows 24 px right of its anchor: the corner at the pointer
        spot.y = pos.y
        menu.title = n > 1 ? n + " entries" : ""
        menu.open(spot, [
            { id: "inspect", text: "Inspect with Claude", glyph: "sparkles", keys: "⇧C" },
            { id: "send", text: "Send to Claude…", glyph: "send" },
            { id: "copy", text: n > 1 ? "Copy " + n + " entries" : "Copy", glyph: "copy", keys: "c" }
        ])
    }
    function run(id) {
        if (id === "inspect") app.inspect()
        else if (id === "send") app.toClaude()
        else if (id === "copy") app.copy()
    }

    Item { id: spot; width: 1; height: 0 }
    AppMenu {
        id: menu
        c: root.app.look
        search: false
        menuWidth: 250
        onPicked: item => root.run(item.id)
    }
}
