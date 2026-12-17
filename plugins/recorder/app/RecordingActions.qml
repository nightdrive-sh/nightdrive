import QtQuick

// What can be done to the picked recording, for the view's buttons and the window's keys alike: Rename (F2, asked in
// the window's AppPrompt), Export (e, ExportPanel), Show in Files (o) and Trash (⌘⌫, no question first: the trash keeps
// it, and the toast's Undo, ⌘Z, puts it back). Each says in the toast how it went; rename and trash go through the
// recorder command (`recorder rename|trash|restore|show`), so they are the same as in a terminal or Claude's tools.
// The window's d and e take the marked ones instead, while any are (RecordingMarks, #4128): trashAll, exportAll.
QtObject {
    id: a
    required property var store
    required property var player
    required property var toast
    required property var prompt              // AppPrompt
    required property var exporter            // ExportPanel
    readonly property var rec: store.current

    // A transcription under way writes to the name it began with: rename waits for it, trash stops it
    function busyTranscribing() { const j = rec ? store.job(rec.name) : null; return !!j && j.state !== "failed" }

    function rename() {
        if (!rec) return
        if (busyTranscribing()) { toast.show("It is being transcribed: rename it once that is done, or cancel it (t)."); return }
        const was = rec.name
        prompt.ask("New name", was, name => {
            if (!name || name === was) return
            store.act(["rename", "--", was, name], r => {
                store.picked = r.name
                toast.show("Renamed to " + r.name, { action: "Undo", run: () =>
                    store.act(["rename", "--", r.name, was], () => store.picked = was) })
            })
        })
    }

    function trash() { if (rec) trashAll([rec]) }

    // Each to the trash in turn (`recorder trash` takes one), and one toast for them all once the last is through, its
    // Undo putting back every one that went; one that couldn't go says why (Store's failed) and stays
    function trashAll(recs) {
        if (!recs.length) return
        const names = recs.map(r => r.name)
        const before = store.recordings
        const i = Math.max(0, store.index)
        if (rec && names.indexOf(rec.name) >= 0) player.stop()
        for (const n of names) if (store.job(n)) store.cancelTranscript(n)
        let left = names.length
        const gone = [], files = []
        const settle = () => {
            if (--left > 0 || !gone.length) return
            // The one below the picked one is picked, as Notes does; past the last, the one above
            const rest = before.filter(x => gone.indexOf(x.name) < 0)
            const below = before.slice(i).find(x => gone.indexOf(x.name) < 0)
            store.picked = below ? below.name : rest.length ? rest[rest.length - 1].name : ""
            toast.show("Moved " + (gone.length > 1 ? gone.length + " recordings" : gone[0]) + " to the trash",
                       { action: "Undo", run: () => store.act(["restore", "--"].concat(files), () => store.picked = gone[0]) })
        }
        for (const n of names)
            store.act(["trash", "--", n], r => { gone.push(n); for (const f of r.names || []) files.push(f); settle() }, settle)
    }

    function show() { if (rec) store.run(["show", rec.name]) }
    function exportIt() { if (rec) exporter.open(rec) }
    function exportAll(recs) { exporter.openAll(recs) }
}
