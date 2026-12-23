import QtQuick
import qs.kit

// ⌘K (#5820): the story's files and groups in the tree's order, those in folded groups too, each with the group it is
// in; with something typed the other stories as well. Not while writing, where ⌘K is the text's link (shell.qml).
AppGoTo {
    id: root
    required property QtObject store
    signal went(string id)
    signal story(string name)
    placeholder: "Go to a file, or another story"
    places: () => {
        const title = {}
        for (const r of store.rows) title[r.id] = r.title
        return store.rows.map(r => ({ text: r.title, glyph: r.kind === "group" ? "folder" : "file-text", detail: title[r.parent] || "", id: r.id }))
            .concat(store.projects.filter(p => p.name !== store.project)
                         .map(p => ({ text: p.name, glyph: "book", section: "Stories", story: p.name, whenTyped: true })))
    }
    onPicked: place => place.story !== undefined ? story(place.story) : went(place.id)
}
