import QtQuick
import qs.kit

// ⌘K (#5820): the folders and tags as the sidebar has them, and with something typed the notes by their titles too:
// there are too many of them to list. Not while a note is written in, where ⌘K is its link (shell.qml).
AppGoTo {
    id: root
    required property var win
    required property QtObject store
    placeholder: "Go to a folder, a tag or a note"
    places: () => {
        const count = n => n ? String(n) : ""
        const up = path => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) + "  ·  " : ""
        return [{ text: "All notes", glyph: "notebook-pen", detail: count(store.notes.length), folder: "" }]
            .concat(store.folders.map(f => ({ text: f.name, glyph: "folder", detail: up(f.path) + (f.count || 0), folder: f.path, section: "Folders" })),
                    store.tags.map(t => ({ text: t.name, glyph: "hash", detail: count(t.count), tag: t.name, section: "Tags" })),
                    store.notes.map(n => ({ text: n.title, glyph: "file-text", detail: n.folder || "", note: n.id, section: "Notes", whenTyped: true })))
    }
    onPicked: place => {
        if (place.note !== undefined) win.openNote(place.note)
        else win.openPlace(place)
    }
}
