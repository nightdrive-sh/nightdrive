import QtQuick
import qs.kit
import "Kinds.js" as Kinds
import "Status.js" as Status

// A task's type (#3898): b, or the type on its page, picks it for the task (the marked ones in the list, when there
// are any); f shows only one type's tasks in the list and in the search, till it is set back to every type. The
// filter is the window's own, not kept: a window opened again shows every task.
Item {
    id: menus
    required property var c
    required property var app
    required property var edits
    property string filter: ""          // "", or a type: only its tasks are shown (shell.qml's shown)
    readonly property bool shown: setMenu.shown || filterMenu.shown
    signal closed()
    property var picking: []

    function pick(anchor, ts) {
        if (!ts.length) return
        picking = ts
        const now = ts.every(t => (t.kind || "") === (ts[0].kind || "")) ? ts[0].kind || "" : null
        setMenu.title = ts.length === 1 ? "Type of #" + (ts[0].number || "") : "Type of " + ts.length + " tasks"
        setMenu.open(anchor, Kinds.all.map(k => ({ text: k.label, id: k.id, glyph: k.icon, detail: now === k.id ? "now" : "" }))
                     .concat([{ text: "None", id: "", glyph: "x", detail: now === "" ? "now" : "", line: true }]))
    }
    function pickFilter(anchor) {
        filterMenu.open(anchor, [{ text: "Every type", id: "", glyph: "list", detail: filter === "" ? "now" : "" }]
                        .concat(Kinds.all.map(k => ({ text: "Only " + k.plural.toLowerCase(), id: k.id, glyph: k.icon,
                                                      detail: filter === k.id ? "now" : "" }))))
    }

    AppMenu {
        id: setMenu
        c: menus.c
        gone: Status.gone(menus.picking, menus.app.tasks)
        menuWidth: 220
        onPicked: item => {
            const ts = menus.picking.filter(t => (t.kind || "") !== item.id)
            if (ts.length === 1) menus.edits.setKind(ts[0], item.id)
            else if (ts.length) menus.edits.setKindAll(ts, item.id)
        }
        onClosed: menus.closed()
    }
    AppMenu {
        id: filterMenu
        c: menus.c
        title: "Show"
        menuWidth: 220
        onPicked: item => { menus.filter = item.id; menus.app.unpick() }
        onClosed: menus.closed()
    }
}
