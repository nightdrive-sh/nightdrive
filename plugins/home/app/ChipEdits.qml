import QtQuick
import qs
import qs.kit
import "Chips.js" as Chips
import "Page.js" as Page

// Changing the row of chips by hand (#5128): Chip…'s search, what a chip's own menu has, and the name, the move and the
// removal the keys do too. PageEdits.qml has the page's menus and sends here what is a chip's.
Item {
    id: root
    required property Item edits          // PageEdits
    readonly property QtObject c: edits.c
    readonly property QtObject store: edits.store
    readonly property bool asking: menu.shown

    function nameOf(chip) { return Chips.known(store.chipDomains, chip) ? store.nameOf(edits.room, { id: chip.entity, name: chip.name }) : "The chip" }

    // What a chip can show and the row doesn't yet: the group's own area first, as Add's
    function add() {
        const r = edits.room
        if (!r) return
        store.loadAll(() => {
            if (edits.held || !edits.room || edits.room.id !== r.id) return
            const have = Page.chips(edits.room).map(c => c.entity)
            const can = store.all.filter(d => store.chipDomains.indexOf(d.domain) >= 0 && have.indexOf(d.id) < 0)
            const rows = edits.sorted(can).map(d => {
                const row = edits.rowOf(d)
                if (d.type === "chip") { row.glyph = "shield"; row.detail = row.detail || "Alarm" }
                row.run = () => root.store.edit(["chip", "add", r.id, d.id], id => root.edits.shown(Page.chipKey({ id: id })))
                return row
            })
            menu.title = "A chip under " + r.name
            edits.under(menu, edits.page.addButton, rows)
        })
    }
    function rename(chip) {
        const r = edits.room
        if (!known(chip)) return
        edits.prompt.ask("The chip's name", chip.name || "", name => root.store.edit(["chip", "rename", r.id, chip.id, name]), -1,
                         "Shown before the value. Empty: the value alone, with the name in its tip.")
    }
    function known(chip) {
        if (Chips.known(store.chipDomains, chip)) return true
        edits.toast.show("It needs a newer Home to be changed")
        return false
    }
    function remove(chip) { edits.undoably(["chip", "remove", edits.room.id, chip.id], nameOf(chip) + " is out of the row", Page.chipKey(chip)) }
    // index: its place once it is out of where it was
    function moveTo(chip, index) {
        const key = Page.chipKey(chip)
        store.edit(["chip", "move", edits.room.id, chip.id, String(index)], () => root.edits.shown(key))
    }
    function move(chip, d) {
        const all = Page.chips(edits.room), to = all.findIndex(c => c.id === chip.id) + d
        if (to >= 0 && to < all.length) moveTo(chip, to)
    }
    // The menu's rows of a picked chip, as PageEdits.rows() takes them
    function rows(chip, row) {
        const r = edits.room, name = nameOf(chip)
        if (Chips.known(store.chipDomains, chip)) {
            const now = chip.glyph || Chips.glyph(store.things.states[chip.entity] || null, chip.entity.split(".")[0])
            row(name, "Name…", "pencil", () => root.rename(chip), { keys: "r" })
            row(name, "Icon…", "shapes", () => root.edits.icons.ask("An icon for " + name, now, g => root.store.edit(["chip", "glyph", r.id, chip.id, g])))
        }
        row(name, "Remove", "x", () => root.remove(chip), { keys: "d" })
    }

    AppMenu {
        id: menu
        c: root.c
        menuWidth: 360
        onPicked: item => item.run()
        onClosed: root.edits.closed()
    }
}
