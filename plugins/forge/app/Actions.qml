import QtQuick

// What is done to a print: added, renamed, to the trash (both with Undo in the toast), and printed, and to
// the print on the printer. Nothing goes to the printer before the user has said the bed is empty (ReadyPanel): only they
// can see it. --yes tells nightforge it was asked.
Item {
    id: actions
    required property var app               // the window: openPrint(), gone(), atEase
    required property var store
    required property var toast
    required property var prompt            // an AppPrompt
    required property var stopper           // an AppConfirm
    property bool sending: false            // a print on its way to the printer: sliced first if need be

    // --- Adding ---
    FilePicker { id: picker; onChosen: paths => actions.add(paths) }
    function choose() { picker.open() }
    // Each in turn; one alone opens, as its material and copies come next. One that fails says why, the others go on
    function add(paths) {
        let left = paths.length
        const done = []
        const settle = () => {
            if (--left > 0) return
            if (!done.length) return
            const last = done[done.length - 1]
            store.search("")
            store.picked = last.id
            if (done.length === 1 && paths.length === 1) {
                toast.show(last.new ? "Added " + last.name : last.name + " was in the library already")
                store.keepRow(last)
                app.openPrint(last.id)
            } else toast.show("Added " + done.length + (done.length === 1 ? " model" : " models"))
        }
        if (left) toast.show("Adding " + (left === 1 ? paths[0].split("/").pop() : left + " models") + "…", { sticky: true })
        for (const p of paths) store.act(["add", p], d => { done.push(d); settle() }, settle)
    }
    // Files dropped on the window (file:// URLs)
    function drop(e) {
        const paths = e.urls.map(u => u.toString()).filter(u => u.startsWith("file://")).map(u => decodeURIComponent(u.slice(7)))
        if (!paths.length) { toast.show("Only files can be dropped here: download the model first", { danger: true }); return }
        e.accept(Qt.CopyAction)             // never a move: the file stays where it was
        add(paths)
    }

    // --- Changing ---
    function rename(p) {
        if (p) prompt.ask("New name", p.name, name => {
            if (name && name !== p.name) store.act(["rename", "--", p.id, name], d =>
                toast.show("Renamed to " + d.name, { action: "Undo", run: () => store.act(["rename", "--", p.id, d.was]) }))
        })
    }
    // An id already on its way is not sent again: a second `trash` of it would fail, and its error replace the Undo (#4790).
    // One trashed stays here until the library has been read again: until then the list still shows it, and a second
    // press would send it again. A failed one is free at once.
    property var trashing: ({})             // id → "sent", or "done" until the list changes
    function trashed(id) { trashing[id] = "done" }
    function trash(p) {
        if (!p || trashing[p.id]) return
        trashing[p.id] = "sent"
        store.act(["trash", p.id], d => {
            trashed(p.id)
            app.gone(p.id)
            toast.show("Moved " + d.name + " to the trash", { action: "Undo", run: () =>
                store.act(["restore", d.trashed], () => store.show(p.id)) })
        }, () => delete trashing[p.id])
    }

    // The marked ones (LibraryMarks), with one Undo for them all
    function trashAll(ps) {
        ps = ps.filter(p => !trashing[p.id])
        let left = ps.length
        const gone = []
        const settle = () => {
            if (--left > 0 || !gone.length) return
            toast.show("Moved " + (gone.length === 1 ? gone[0].name : gone.length + " prints") + " to the trash", { action: "Undo", run: () => {
                for (const d of gone) store.act(["restore", d.trashed])
            } })
        }
        for (const p of ps) {
            trashing[p.id] = "sent"
            store.act(["trash", p.id], d => { trashed(p.id); gone.push(d); settle() }, () => { delete trashing[p.id]; settle() })
        }
    }

    // --- Printing: p's settings as they are, or the open page's choices (draft). ReadyPanel asks while there is a pending ---
    property var pending: null              // { p, draft, material }: material is p's own or f's, without a draft
    readonly property string material: !pending ? "" : pending.draft ? pending.draft.material : pending.material
    readonly property int copies: !pending ? 1 : pending.draft ? pending.draft.copies : pending.p.copies
    // What it takes, or took with the last choices while these are worked out: close enough to say when it is ready
    readonly property var row: pending ? store.find(pending.p.id) || pending.p : null
    readonly property var roughly: !pending ? null : pending.draft && pending.draft.item ? pending.draft.item.estimate : row.estimate
    property bool noEstimate: false         // it can't be worked out: what is wrong is told when it is printed
    readonly property var estimate: !pending ? null : pending.draft ? (pending.draft.fresh ? pending.draft.item.estimate : null)
                                  : pending.material === row.material ? row.estimate : null
    function printIt(p, draft) {
        if (!p || sending) return
        const s = store.printer
        const no = s.state === "unset" ? "No printer yet: ⌘, sets it up"
                 : s.state === "offline" ? "The printer's server doesn't answer"
                 : s.busy ? "The printer is busy with " + s.name
                 : store.waiting ? store.waiting.name + " waits to be printed at " + store.when(store.waiting.start * 1000) + ": ⇧S cancels it" : ""
        if (no) { toast.show(no, { danger: true }); return }
        noEstimate = false
        pending = { p: p, draft: draft, material: p.material }
        if (!draft && !p.estimate) store.act(["slice", p.id], d => store.keepRow(d), () => noEstimate = true)
    }
    function cancelWaiting() {
        if (store.waiting && !store.busy) store.act(["cancel"], d => { toast.show(d.name + " won't be printed"); store.readStatus() }, () => store.readStatus())
    }
    // One asked for by its id (the launcher's Print again), once the library and the printer have been read: a window just
    // opened has neither
    property string againId: ""
    function printAgain(id) { finished = null; againId = id; lookForAgain() }
    function lookForAgain() {
        if (!againId || !store.loaded || store.printer.state === "") return
        const p = store.find(againId)
        againId = ""
        if (!p) return
        store.search("")
        store.picked = p.id
        printIt(p, null)
    }
    Connections {
        target: actions.store
        function onLoadedChanged() { actions.lookForAgain() }
        function onPrinterChanged() { actions.lookForAgain() }
        function onPrintsChanged() { for (const id in actions.trashing) if (actions.trashing[id] === "done") delete actions.trashing[id] }
    }
    function nextMaterial() {
        const ms = store.materials
        if (!pending || ms.length < 2) return
        const next = ms[(ms.findIndex(m => m.id === material) + 1) % ms.length].id
        if (pending.draft) pending.draft.setMaterial(next)
        else pending = { p: pending.p, draft: null, material: next }
    }
    // ready: when it is to be ready (ms), begun later by itself; 0 begins it now. watched: Claude watches it (#4477)
    function answered(ok, ready, watched) {
        const it = pending
        if (!it) return
        const args = it.draft ? it.draft.args : ["--material", it.material]
        pending = null
        if (!ok) return
        sending = true
        toast.show("Sending " + it.p.name + " to the printer…", { sticky: true })
        store.act(["print", it.p.id].concat(args, ["--yes"], ready ? ["--ready", String(Math.round(ready / 1000))] : [], watched ? ["--guard"] : []), d => {
            sending = false
            toast.show(d.waiting ? it.p.name + " starts at " + store.when(d.waiting.start * 1000) + " and is ready " + store.when(d.waiting.ready * 1000)
                     : "Printing " + it.p.name)
            store.readStatus()
        }, () => sending = false)
    }

    // --- The print under way ---
    function pauseOrGo() {
        if (store.printing && !store.busy) store.act([store.printer.state === "paused" ? "resume" : "pause"], () => store.readStatus())
    }
    property bool stopping: false           // the question is up
    onStoppingChanged: if (stopping) {
        stopper.question = "Stop printing " + (store.printer.name || "it") + "?"
        stopper.detail = Math.round(store.printer.progress || 0) + " % of it is done, and it can't go on from there later."
    }
    function askStop() { if (store.printing) stopping = true }
    // Claude's watch over it (#4477): on or off for this print, its looks taken by the watch service (lib/guard.py)
    function toggleWatch() {
        const g = store.printer.guard
        if (!store.printing || store.busy || !g) return
        store.act(["guard", g.on ? "off" : "on"], d => { toast.show(d.now === "on" ? "Claude watches " + d.name : "Claude doesn't watch " + d.name); store.readStatus() })
    }
    function stopAnswered(ok) {
        stopping = false
        if (ok && store.printing) store.act(["stop"], d => { toast.show("Stopped " + (d.name || "the print")); store.readStatus() })
    }

    // --- A print that got ready: asked once how it came out, when nothing else has the keyboard ---
    property var finished: null             // the print DonePanel is about
    property string wanted: ""              // one asked for by its id (the notification's Open)
    property var asked: ({})                // answered or left, before the library has been read again
    function key(p) { return p.id + " " + p.last.at }
    function lookForFinished() {
        if (!store.loaded || finished || pending || stopping || againId) return
        if (wanted) {
            const p = store.find(wanted)
            wanted = ""
            if (p && p.last && p.last.result === "done") finished = p
            else if (p) app.openPrint(p.id)
            return
        }
        if (!app.atEase) return
        const last = store.prints.filter(p => p.last).sort((a, b) => b.last.at - a.last.at)[0]
        if (last && last.last.result === "done" && !last.last.rating && !asked[key(last)]) finished = last
    }
    function showResult(id) { finished = null; wanted = id; lookForFinished() }
    function rated(rating, note, again) {
        const p = finished
        if (!p) return
        asked[key(p)] = true
        finished = null
        // Left unanswered: an answer given earlier stays
        if (rating || !p.last.rating)
            store.act(["rate", p.id, rating || "none", "--at", String(p.last.at)].concat(note ? ["--note=" + note] : []))
        if (again) printIt(p, null)
    }
}
