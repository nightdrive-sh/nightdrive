import QtQuick
import qs.kit

// The marked prints on one plate (#4585): `nightforge plate` lays them out and makes a print of them, which opens on its
// page, where ⏎ prints it. When their materials differ it asks which one is for them all. A model that had no room stays
// marked, so p on the library makes the next plate, and the page says which it was (leftOver).
Item {
    id: root
    required property QtObject c
    required property var app               // the window: openPrint()
    required property var store
    required property var marks             // LibraryMarks
    required property var actions
    required property var toast
    property bool working: false
    property var leftOver: null                 // { id: the plate's, text }

    function start(anchor) {
        const ps = marks.prints
        if (working || !ps.length) return
        if (ps.length === 1) { actions.printIt(ps[0], null); return }
        const of = id => ps.filter(p => p.material === id).length
        const ms = store.materials.filter(m => of(m.id))
        if (ms.length > 1) menu.open(anchor, ms.map(m => ({ text: m.name, id: m.id, glyph: "box", detail: of(m.id) + " of " + ps.length })))
        else make(ps[0].material)
    }
    function make(material) {
        const ps = marks.prints
        working = true
        toast.show("Laying " + ps.length + " models on the bed…", { sticky: true })
        store.act(["plate"].concat(ps.map(p => p.id), ["--material", material]), d => {
            working = false
            const words = d.left.map(l => l.all ? l.name : l.copies + " of " + l.name)
            leftOver = words.length ? { id: d.id, text: words.join(", ") } : null
            marks.only(d.left.filter(l => l.all).map(l => l.id))
            store.search("")
            store.keepRow(d)
            app.openPrint(d.id)
            const text = leftOver ? "Left for the next plate: " + leftOver.text : "They all fit on one plate"
            toast.show(text, d.new ? { action: "Undo", run: () => undo(d, ps) } : {})
        }, () => working = false)
    }
    // The plate away again, and the marks as they were
    function undo(d, ps) {
        store.act(["trash", d.id], () => { app.gone(d.id); marks.only(ps.map(p => p.id)); leftOver = null })
    }

    AppMenu {
        id: menu
        c: root.c
        title: "One material for them all"
        search: false
        onPicked: item => root.make(item.id)
    }
}
