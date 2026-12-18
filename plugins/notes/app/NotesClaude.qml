import QtQuick
import qs.kit

// Claude beside the open note (#5131): the kit's ClaudeChat over `notes chat` (lib/note_chat.py), one conversation for
// Notes. What is written goes with the note on show and what is selected in it, once the note is saved, so Claude reads
// what the user sees; what it changes comes back as any change from outside (Store's watch), a step of the note's ⌘Z.
ClaudeChat {
    id: pane
    required property var store
    required property var view              // NoteView
    readonly property var ed: view.noteEditor.markdown
    readonly property bool selected: ed.open && ed.selectionStart < ed.selectionEnd
    signal openNote(string id)              // a note's link in a reply
    command: [store.command]
    failure: "That didn't work: notes log says why."
    canArgs: ["chat", "can"]
    chat: can ? ["chat"] : []
    where: "notes"
    watches: true
    undoes: true
    sayWith: about
    answerPlaced: true
    emptyTitle: "Ask Claude about your notes"
    emptyText: "It can shorten or tidy the open note, or what you select in it, go on from where you are, and find what you "
               + "have written before. You see a change at once, and ⌘Z takes it back. It deletes nothing."
    startHint: selected ? "About the selected text…" : "Shorten this note…"
    hint: selected ? "About the selected text…" : "Message Claude…"
    onOpenRef: id => openNote(id)

    // A note the conversation made (notes_create, #5471), as its card shows it: its title, folder and when it was last
    // changed; before the list is read its title alone, and null once it is gone. A note's id is its path, so one renamed
    // or moved since is "No longer here" too: its new name isn't known from the old
    itemLook: ref => {
        if (!store.loaded) return undefined
        const n = store.notes.find(x => x.id === ref)
        if (!n) return null
        return { name: n.title, glyph: "file-text",
                 facts: [n.folder || "Notes", n.modified ? Regional.age(new Date(n.modified)) : ""] }
    }
    onOpenItem: ref => openNote(ref)

    // The note on show, for the command. Places as whole characters: Python counts an emoji as one, JavaScript as two
    function about() {
        if (!ed.open) return []
        const note = ["--note=" + ed.fileId]
        if (ed.conflicted) return note.concat(["--conflict=1"])
        const t = ed.text, sum = Qt.md5(t)
        const at = p => p - (t.slice(0, p).match(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g) || []).length
        if (selected) return note.concat(["--selection=" + at(ed.selectionStart) + ":" + at(ed.selectionEnd) + ":" + sum])
        return view.noteEditor.placed ? note.concat(["--cursor=" + at(ed.cursor) + ":" + sum]) : note
    }
}
