import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// What is open and not saved, kept past the window (#4771). Which files are open, their cursor and scroll, and the one
// shown: over a restart, a crash and a reload (the kit's AppPlace, #5906). Their unsaved text over a reload with those
// (a kit change landed or `nightdrive update` reloads Text), and over the window's end, a crash or a kill (#5045) as
// drafts on disk (lib/kept.py), which come back after the user's own close too. All of it comes back through the window's
// own opening, in its queue.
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

    // Where a doc is, for the place on the disk: never its text, which is the drafts'
    function spot(d) {
        const p = d.untitled ? { untitled: d.name, dir: d.dir } : { path: d.path }
        p.cursor = d.area.cursorPosition
        p.y = d.scrolled
        p.draft = d.draft
        return p
    }
    // One still to be opened: its spot too, so a crash meanwhile loses none
    function spotOf(job) {
        const k = job.kept
        if (!k) return { path: job.path }
        return { path: k.path, untitled: k.untitled, dir: k.dir, cursor: k.cursor, y: k.y, draft: k.id || k.draft, shown: k.shown }
    }
    // A doc as it is put back: text only when it isn't saved, as the file has the rest
    function entry(d) {
        const p = spot(d)
        if (d.dirty || d.gone) { p.text = d.area.text; p.base = d.origin || Qt.md5(d.base) }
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
        const all = f => win.docs.map(d => Object.assign(f(d), { shown: d === win.doc }))
        place.more = null           // else the state's change would write a big file's text once more, before more's own
        place.state = { docs: all(spot).concat(win.waiting().map(spotOf)), sidebar: win.sidebarChoice }
        place.more = { docs: all(entry).concat(pending()), disk: Object.keys(disk) }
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

    AppPlace {
        id: place
        name: "text"
        wait: true
        onLoaded: k => {
            const reloaded = !!k && !!k.disk        // else the place on the disk, or null after the user's own close
            if (k) root.win.sidebarChoice = k.sidebar === undefined ? null : k.sidebar
            if (reloaded) {
                // Dropped by now perhaps, or kept with older text: sync does either again
                for (const id of k.disk) root.disk[id] = -1
                for (const d of k.docs || []) root.win.openKept(d)
                root.now()
                done()
            }
            // The last window's, after the reload's, which are on disk too and not opened twice
            keeper.run(["python3", root.script, "take"].concat(root.owner), null, (code, out, err) => {
                if (code !== 0) root.win.failed("Couldn't look for text that wasn't saved last time: " + err)
                let kept = []
                try { kept = JSON.parse(out) } catch (e) {}
                if (!reloaded) { root.putBack(k && Array.isArray(k.docs) ? k.docs : [], kept); return }
                const known = root.ours().concat(Object.keys(root.disk))
                for (const d of kept) {
                    if (known.includes(d.id)) { if (!(d.id in root.disk)) root.disk[d.id] = -1 }
                    else root.win.openKept(d)
                }
                root.changed()
            })
        }
    }
    // The files open before a restart or a crash in their order, each with its draft, if it has one; then the drafts of
    // none of them. A file asked for meanwhile (`text FILE` started Text) stays the one shown.
    // An untitled one without a draft was empty: it doesn't come back.
    // A draft not among those taken is another window's that still runs, or couldn't be read: the file opens without its
    // id, or saving it here would drop that text
    function putBack(spots, drafts) {
        const asked = win.docs.length > 0 || win.waiting().length > 0
        const all = spots.map(s => Object.assign({}, s, { draft: "" }, drafts.find(d => s.draft && d.id === s.draft), { cursor: s.cursor }))
                         .filter(s => s.path || s.id)
                         .concat(drafts.filter(d => !spots.some(s => s.draft === d.id)))
        for (const s of all) win.openKept(asked ? Object.assign(s, { shown: false }) : s)
        now()
        place.done()
    }
    // `text restart` (kit/app.sh): unasked, what isn't saved kept
    IpcHandler { target: "leave"; function quit(): void { root.now(); place.leave(); root.leave(true) } }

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
        store(docs.map(entry), (code, out, err) => {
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
        place.close()                           // the user's own close, unless a restart has said place.leave()
        soon.stop()
        const left = (docsToo ? win.unsaved().map(entry) : []).concat(pending().filter(p => typeof p.text === "string"))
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
