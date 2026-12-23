import QtQuick
import qs.kit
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
        for (const r of store.rooms) for (const s of Page.sections(r)) for (const b of s.blocks)
            if (Page.known(store.types, b))
                out.push({ text: store.blockName(r, b), room: r.id, key: b.id, inside: s, glyph: b.glyph || store.types[b.type].glyph,
                           detail: r.name + (s.title ? " · " + s.title : ""), section: "On the pages", whenTyped: true })
        return out
    }
}
