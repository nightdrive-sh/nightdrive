import QtQuick

// A message's notes in the thread (Thread.qml), under its text or its folded tile: each a tile (NoteTile), or a field
// while it is edited (NoteField), and last the field for a new one.
Column {
    id: root
    required property QtObject c
    required property var app           // shell.qml's window: notes (NoteBook)
    required property var thread
    required property var msg
    property var menu: null             // MessageMenu
    readonly property var book: app.notes
    readonly property var notes: book.of(msg.id)
    // The fields that aren't a note's here: a new one's, and one whose note was deleted meanwhile, its text kept. As a
    // string, so that a key typed in a field (book.open) doesn't make the fields anew
    readonly property string fields: JSON.stringify(Object.keys(book.open).map(k => book.open[k])
        .filter(o => o.message === msg.id && !notes.some(n => n.id === o.note)).map(o => o.note))
    readonly property bool any: notes.length > 0 || fields !== "[]"
    spacing: 6
    visible: any

    function itemOf(note) {
        for (let i = 0; i < tiles.count; i++) if (tiles.itemAt(i).modelData.id === note) return tiles.itemAt(i)
        return null
    }
    Repeater {
        id: tiles
        model: root.notes
        delegate: Loader {
            id: slot
            required property var modelData
            readonly property bool editing: root.book.writing(root.msg.id, modelData.id) !== null
            width: root.width
            sourceComponent: editing ? field : tile
            Component {
                id: tile
                NoteTile {
                    c: root.c; app: root.app; note: slot.modelData; openLink: root.thread.openLink
                    picked: root.thread.pick.on(root.msg.id, note.id)
                    onEdit: root.thread.pick.write(root.msg.id, note.id)
                    onMenu: pos => { if (root.menu) root.menu.note(slot, pos, slot.modelData) }
                }
            }
            Component { id: field; NoteField { c: root.c; book: root.book; thread: root.thread; message: root.msg.id; note: slot.modelData.id } }
        }
    }
    Repeater {
        model: JSON.parse(root.fields)
        delegate: NoteField {
            required property string modelData
            width: root.width
            c: root.c; book: root.book; thread: root.thread; message: root.msg.id; note: modelData
        }
    }
}
