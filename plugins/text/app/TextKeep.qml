import QtQuick
import Quickshell
import qs.kit

// What is open and not saved, kept past the window (#4771): over a reload (the kit's AppKeep; a kit change landed or
// `nightdrive update` reloads Text) every open file with its unsaved text, cursor and the one shown; over the window's
// end, a crash or a kill too (#5045), the unsaved ones' drafts on disk (lib/kept.py). Both come back through the
// window's own opening, in its queue.
// A draft is on disk from the first moments of writing until its text is saved or thrown away, the window open or not:
// sync() brings the disk to that, and is the only one that drops any.
// A Scope beside the window: a reload reaches a PersistentProperties there, not inside a window.
Scope {
    id: root
    required property var win                   // shell.qml's window
    readonly property string script: Quickshell.shellDir + "/../lib/kept.py"
    readonly property var owner: ["--owner", String(Quickshell.processId)]
    // The drafts on disk that are this window's: each one's id, and the Doc.rev it has there (-1: to be kept again)
    property var disk: ({})

    // A doc as it is put back: text only when it isn't saved, as the file has the rest
    function place(d) {
        const p = d.untitled ? { untitled: d.name, dir: d.dir } : { path: d.path }
        if (d.dirty || d.gone) { p.text = d.area.text; p.base = d.origin || Qt.md5(d.base) }
        p.cursor = d.area.cursorPosition
        p.draft = d.draft
        return p
    }
    // Those still to be opened after a reload count too, or a second reload or a close before their read loses them.
    // What is on disk (id) stays there.
    function pending() { return win.waiting().filter(j => !(j.kept && j.kept.id)).map(j => j.kept || { path: j.path }) }
    // Every draft the window has, open or on its way
    function ours() { return win.docs.map(d => d.draft).concat(win.waiting().map(j => j.kept ? j.kept.id || j.kept.draft : "")) }

    // Not a binding: with a big file each key would write all of its text again. A moment after a change, and right
    // before the reload (AppReload's reloading), so the last keys are in it.
    function now() {
        later.stop()
        keep.state = {
            docs: win.docs.map(d => Object.assign(place(d), { shown: d === win.doc })).concat(pending()),
            sidebar: win.sidebarChoice,
            disk: Object.keys(disk)
        }
    }
    function changed() {
        if (!later.running) later.start()
        if (!soon.running) soon.start()
    }
    Timer { id: later; interval: 500; onTriggered: root.now() }
    // From the first change, not the last one, so writing on and on is kept too. With a big file still being kept it
    // waits for that.
    Timer { id: soon; interval: 1500; onTriggered: if (keeper.busy) start(); else root.sync() }
    Connections {
        target: root.win
        function onDocsChanged() { root.changed() }
        function onCurrentChanged() { root.changed() }
        function onSidebarChoiceChanged() { root.changed() }
    }

    AppKeep {
        id: keep
        name: "text"
        wait: true
        onLoaded: k => {
            if (k) {
                root.win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
                // Dropped by now perhaps, or kept with older text: sync does either again
                for (const id of k.disk || []) root.disk[id] = -1
                for (const d of k.docs || []) root.win.openKept(d)
            }
            root.now()
            done()
            // The last window's, after the reload's, which are on disk too and not opened twice
            keeper.run(["python3", root.script, "take"].concat(root.owner), null, (code, out, err) => {
                if (code !== 0) root.win.failed("Couldn't look for text that wasn't saved last time: " + err)
                let kept = []
                try { kept = JSON.parse(out) } catch (e) {}
                const known = root.ours().concat(Object.keys(root.disk))
                for (const d of kept) {
                    if (known.includes(d.id)) { if (!(d.id in root.disk)) root.disk[d.id] = -1 }
                    else root.win.openKept(d)
                }
                root.changed()
            })
        }
    }

    // A kept one is in the window now, as d, whose draft it is from here on. d may have one on disk already (the file
    // was open, with the same text): then this one belongs to no doc and sync drops it.
    function opened(d, kept) {
        const id = kept.id || kept.draft
        if (!id) return
        if (!(d.draft in disk)) d.draft = id
        if (kept.id) disk[id] = -1
    }

    // The disk to what isn't saved now: kept when it changed since, dropped when it is saved or thrown away
    function sync() {
        soon.stop()
        if (quitting) return                    // leave has said what stays
        const left = win.unsaved()
        write(left.filter(d => disk[d.draft] !== d.rev))
        const stay = left.map(d => d.draft).concat(win.waiting().map(j => j.kept ? j.kept.id || j.kept.draft : ""))
        drop(Object.keys(disk).filter(id => !stay.includes(id)))
    }
    function write(docs) {
        if (!docs.length) return
        const had = docs.map(d => ({ id: d.draft, rev: d.rev }))
        had.forEach(h => disk[h.id] = h.rev)
        store(docs.map(place), (code, out, err) => {
            if (code !== 0) had.forEach(h => { if (disk[h.id] === h.rev) disk[h.id] = -1 })
            tried(code === 0, "What isn't saved couldn't be kept, save it: " + err)
        })
    }
    // Said once, not at every try, until one goes through (a full disk); tried again in a moment
    property bool failing: false
    function tried(ok, why) {
        if (!ok && !failing) win.failed(why)
        failing = !ok
        if (!ok) soon.start()
    }
    function store(places, then) {
        keeper.run(["python3", script, "keep"].concat(owner), JSON.stringify(places.map(p => Object.assign({ id: p.draft }, p))), then)
    }
    function drop(ids) {
        if (!ids.length) return
        ids.forEach(id => disk[id] = "dropping")
        keeper.run(["python3", script, "drop"].concat(ids), null, (code, out, err) => {
            for (const id of ids) {
                if (disk[id] !== "dropping") continue                               // kept again meanwhile: stays
                if (code === 0) delete disk[id]; else disk[id] = -1
            }
            if (code !== 0) tried(false, "A draft no longer needed couldn't be removed: " + err)
        })
    }

    // Quits once the disk has what isn't saved, for the next time: the docs' too when the window was closed unasked;
    // after ⌘Q's question theirs are dropped (saved, or not wanted), and only what was still to be opened stays, which
    // it couldn't ask about
    function leave(docsToo) {
        if (quitting) return                    // ⌘W right after Don't save would keep it after all
        soon.stop()
        const left = (docsToo ? win.unsaved().map(place) : []).concat(pending().filter(p => typeof p.text === "string"))
        const stay = left.map(p => p.draft).concat(win.waiting().map(j => j.kept ? j.kept.id : ""))
        // The window is gone or going: only a notification can still say it
        if (left.length) store(left, (code, out, err) => {
            if (code !== 0) Quickshell.execDetached(["notify-send", "-a", "Text", "Text that wasn't saved is lost", err])
        })
        drop(Object.keys(disk).filter(id => !stay.includes(id)))
        quitting = true
        if (!keeper.busy) Qt.quit()
    }
    property bool quitting: false

    Run { id: keeper; onBusyChanged: if (!busy && root.quitting) Qt.quit() }
}
