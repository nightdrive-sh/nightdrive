import QtQuick
import qs.kit
import "Chips.js" as Chips
import "Page.js" as Page

// ⌘K (#5819): the groups as the sidebar has them, under their headings, each with how many of its lights are on. With
// something typed also what is on their pages, by the name shown there: one light among dozens is looked up, not listed.
AppGoTo {
    id: root
    required property QtObject store
    placeholder: "Go to a group, or something on a page"
    places: () => groups().concat(things())

    function groups() {
        return store.rooms.map((r, i) => {
            const on = store.onCount(r)
            // One without a heading after a heading's: a line, so it isn't taken for theirs (the sidebar's gap)
            return { text: r.name, room: r.id, glyph: r.glyph || "house", tint: store.tintOf(r), detail: on ? String(on) : "",
                     section: r.group || "", line: i > 0 && !r.group && !!store.rooms[i - 1].group }
        })
    }
    function things() {
        const out = []
        for (const r of store.rooms) for (const p of Page.places(store.types, r, true)) {
            const row = look(r, p)
            if (row) out.push(Object.assign(row, { room: r.id, key: p.key, section: "On the pages", whenTyped: true,
                                                   detail: r.name + (p.section && p.section.title ? " · " + p.section.title : "") }))
        }
        return out
    }
    // A chip, a block or a light in a group of them by its name; null for a section, and for what this Home can't show
    function look(r, p) {
        if (p.kind === "chip") return Chips.known(store.chipDomains, p.chip)
            ? { text: store.nameOf(r, { id: p.chip.entity, name: p.chip.name }), glyph: p.chip.glyph || "rectangle-ellipsis" } : null
        if (p.kind === "member") return { text: store.nameOf(r, r.lights.find(l => l.id === p.id) || { id: p.id }), glyph: "lightbulb" }
        return p.kind === "block" && Page.known(store.types, p.block)
            ? { text: store.blockName(r, p.block), glyph: p.block.glyph || store.types[p.block.type].glyph } : null
    }
}
