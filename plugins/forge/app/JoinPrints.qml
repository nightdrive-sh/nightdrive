import QtQuick
import qs.kit

// Prints joined as one model and one print (#5495, `nightforge join`, lib/join.py): the marked ones, or a group's
// parts, from the library's menu. A split's parts go back where the whole had them; others lie side by side. When
// their materials differ it asks which one is for it. The joined print opens on its page, and they go to the trash:
// Undo brings them back and sends the joined one there. Claude's accepted join (ModelChat) ends here too, in done().
Item {
    id: root
    required property QtObject c
    required property var app               // the window: openPrint(), gone()
    required property var store
    required property var marks             // LibraryMarks
    required property var groups            // GroupActions: prints()
    required property var toast
    property bool working: false
    property var prints: []                 // those being joined, while the material menu is up

    // rows: prints or a group's row, as the library's menu has them; anchor: where the material menu opens
    function start(rows, anchor) {
        const ps = groups.prints(rows)
        if (working) return
        if (ps.length < 2) { toast.show("Mark two or more prints to join them"); return }
        prints = ps
        const of = id => ps.filter(p => p.material === id).length
        const ms = store.materials.filter(m => of(m.id))
        if (ms.length > 1) menu.open(anchor, ms.map(m => ({ text: m.name, id: m.id, glyph: "box", detail: of(m.id) + " of " + ps.length })))
        else make(ps[0].material)
    }
    function make(material) {
        const ps = prints
        working = true
        toast.show("Joining " + ps.length + " prints…", { sticky: true })
        store.act(["join", "--id", "--material", material, "--"].concat(ps.map(p => p.id)), d => {
            working = false
            marks.clear()
            done(d)
        }, () => working = false)
    }
    // d: join's answer (id, name, back, joined, trashed, notes)
    function done(d) {
        for (const j of d.joined) app.gone(j.id)
        store.search("")
        store.picked = d.id
        app.openPrint(d.id)
        toast.show("Joined " + d.joined.length + " prints as " + d.name + (d.notes.length ? ". " + d.notes.join(". ") : ""),
                   { action: "Undo", run: () => undo(d) })
    }
    // They come back first: a restore that failed leaves the joined one, never all of them in the trash
    function undo(d) {
        let left = d.trashed.length
        for (const t of d.trashed) store.act(["restore", t], () => {
            if (--left === 0) store.act(["trash", d.id], () => { app.gone(d.id); store.show(d.joined[0].id) })
        })
    }

    AppMenu {
        id: menu
        c: root.c
        title: "One material for it"
        search: false
        onPicked: item => root.make(item.id)
    }
}
