import QtQuick

// Moving and trashing notes, the picked one or the marked ones (Marks.qml, #4127), with one notice and one Undo for
// them all; and x, which cuts them, then p in another folder, which moves them there. NoteActions runs one command at
// a time, so each note's waits its turn in the window's queue (whenSaved), behind what is being saved. The cut is the
// window's own, not the desktop's clipboard: a note is moved here, not pasted as a file elsewhere (Files does that).
QtObject {
    id: root
    required property var win           // whenSaved(), failed()
    required property QtObject store
    required property QtObject actions  // NoteActions
    required property QtObject view     // NoteView: leave() saves what was written before its file moves
    required property QtObject marks
    required property QtObject toast

    property var cut: []                // the ids x cut, faded in the list until p moves them
    readonly property var cutSet: { const s = {}; for (const id of cut) s[id] = true; return s }

    // What d, m and x act on: the marked notes, else the picked one
    function targets() { return marks.count ? marks.notes.map(n => n.id) : store.note ? [store.note.id] : [] }
    function titleOf(id) { const n = store.notes.find(n => n.id === id); return n ? n.title : id }
    function place(folder) { return folder || "Notes" }
    // The open note among them is left first, without refile (its file moves next anyway); false: a conflict to settle
    function leaveFor(ids) { return ids.indexOf(store.picked) < 0 || view.leave(false) }

    // Runs job(id, then, failed) for each id in the queue, then done(answers) once every one has answered
    function each(ids, job, done) {
        const answers = []
        let left = ids.length
        const settle = () => { if (--left === 0) done(answers) }
        for (const id of ids)
            win.whenSaved(() => job(id, r => { answers.push(r); settle() }, m => { win.failed(m); settle() }))
    }

    // m, a drop on a folder, p: into the folder ("" the top; one not there yet is made). Those moved out of the folder
    // or tag shown leave the list, the open one giving way to the note below it; Undo moves them back.
    function move(ids, folder) {
        if (!ids.length || !leaveFor(ids)) return
        const picked = store.picked
        each(ids, (id, then, failed) => actions.move(id, folder, then, failed), answers => {
            marks.clear()
            const moved = answers.filter(r => r.moved)
            if (!moved.length) return      // all of them there already, as a drop on their own folder
            const mine = moved.find(r => r.old_id === picked)
            const gone = moved.filter(r => !store.under(store.scopeFolder, r.folder)).map(r => r.old_id)
            if (mine && gone.indexOf(mine.old_id) < 0) store.follow(mine.id, mine.old_id)
            else if (gone.length) store.forgetAll(gone)
            else { store.raw = ""; store.refresh() }
            toast.show("Moved " + (moved.length === 1 ? moved[0].title : moved.length + " notes") + " to " + place(folder),
                       { action: "Undo", run: () => unmove(moved, mine) })
        })
    }
    function unmove(moved, mine) {
        each(moved.map(r => r.id), (id, then, failed) => actions.unmove(moved.find(r => r.id === id), then, failed), back => {
            const shown = back.find(b => mine && b.id === mine.old_id) || (back.length === 1 ? back[0] : null)
            if (shown) store.follow(shown.id, shown.old_id)
            else { store.raw = ""; store.refresh() }
        })
    }
    // m: the panel asks where to; several marked go together, "(here)" by their folder when they share one
    function askMove(panel) {
        const ids = targets()
        if (!ids.length || !leaveFor(ids)) return
        const folders = ids.map(id => (store.notes.find(n => n.id === id) || {}).folder || "")
        const note = ids.length === 1 ? store.note && store.note.id === ids[0] ? store.note : store.notes.find(n => n.id === ids[0])
            : { title: ids.length + " notes", folder: folders.every(f => f === folders[0]) ? folders[0] : "\u0000" }
        panel.ask(note, folder => root.move(ids, folder))
    }

    // d: to the trash, no question first: Undo (⌘Z) puts them all back
    function trash(ids) {
        if (!ids.length || !leaveFor(ids)) return
        const picked = store.picked
        each(ids, (id, then, failed) => actions.trash(id, r => then(Object.assign({ was: id }, r)), failed), answers => {
            marks.clear()
            if (!answers.length) return
            const gone = answers.map(r => r.was)
            const names = answers.reduce((all, r) => all.concat(r.names), [])
            store.forgetAll(gone)
            const back = gone.indexOf(picked) >= 0 ? picked : gone[0]
            toast.show("Moved " + (answers.length === 1 ? answers[0].title : answers.length + " notes") + " to the trash",
                       { action: "Undo", run: () => win.whenSaved(() => actions.restore(names, () => store.follow(back), win.failed)) })
        })
    }

    // x: the picked note or the marked ones, faded until p moves them into the folder picked then (a tag isn't one)
    function cutNotes() {
        const ids = targets()
        if (!ids.length) return
        cut = ids
        marks.clear()
        toast.show("Cut " + (ids.length === 1 ? titleOf(ids[0]) : ids.length + " notes") + ": p in another folder moves "
                   + (ids.length === 1 ? "it" : "them") + " there")
    }
    function paste() {
        const ids = cut.filter(id => store.notes.some(n => n.id === id))
        if (!cut.length) toast.show("Nothing cut: x cuts the note, or the marked ones")
        else if (store.scopeTag) toast.show("A tag isn't a folder: pick one to move them into")
        else if (!ids.length) { cut = []; toast.show("The notes cut are no longer there") }
        else if (ids.every(id => ((store.notes.find(n => n.id === id) || {}).folder || "") === store.scopeFolder))
            toast.show("Already in " + place(store.scopeFolder) + ": pick another folder, then p")
        else { cut = []; move(ids, store.scopeFolder) }
    }
    // Esc: a cut let go, nothing moved; false when there was none
    function uncut() { if (!cut.length) return false; cut = []; return true }
}
