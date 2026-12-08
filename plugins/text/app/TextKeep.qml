import QtQuick
import Quickshell
import qs.kit

// What is open and not saved, kept past the window (#4771): over a reload (the kit's AppKeep; a kit change landed or
// `nightdrive update` reloads Text) every open file with its unsaved text, cursor and the one shown; over a closed
// window (lib/kept.py, on disk) the unsaved ones. Both come back through the window's own opening, in its queue.
// A Scope beside the window: a reload reaches a PersistentProperties there, not inside a window.
Scope {
    id: root
    required property var win                   // shell.qml's window
    readonly property string script: Quickshell.shellDir + "/../lib/kept.py"

    // A doc as it is put back: text only when it isn't saved, as the file has the rest
    function place(d) {
        const p = d.untitled ? { untitled: d.name, dir: d.dir } : { path: d.path }
        if (d.dirty || d.gone) { p.text = d.area.text; p.base = Qt.md5(d.base) }
        p.cursor = d.area.cursorPosition
        return p
    }
    // Those still to be opened after a reload count too, or a second reload or a close before their read loses them.
    // What is on disk (id) stays there until it is open.
    function pending() { return win.waiting().filter(j => !(j.kept && j.kept.id)).map(j => j.kept || { path: j.path }) }

    // Not a binding: with a big file each key would write all of its text again. A moment after a change, and right
    // before the reload (AppReload's reloading), so the last keys are in it.
    function now() {
        later.stop()
        keep.state = {
            docs: win.docs.map(d => Object.assign(place(d), { shown: d === win.doc })).concat(pending()),
            sidebar: win.sidebarChoice
        }
    }
    function changed() { if (!later.running) later.start() }
    Timer { id: later; interval: 500; onTriggered: root.now() }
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
                for (const d of k.docs || []) root.win.openKept(d)
            }
            root.now()
            done()
            // The closed window's, after the reload's: each stays on disk until it is in the window (opened)
            keeper.run(["python3", root.script, "list"], null, (code, out) => {
                let kept = []
                try { kept = JSON.parse(out) } catch (e) {}
                kept.forEach(d => root.win.openKept(d))
            })
        }
    }

    // A kept one is in the window now
    function opened(kept) {
        now()
        if (kept.id) keeper.run(["python3", script, "drop", kept.id], null)
    }

    // Quits once what isn't saved is on disk for the next time: the docs' too when the window was closed unasked; after
    // ⌘Q's question only what was still to be opened, which it couldn't ask about
    function leave(docsToo) {
        const left = (docsToo ? win.unsaved().map(place) : []).concat(pending().filter(p => typeof p.text === "string"))
        if (!left.length && !keeper.busy) { Qt.quit(); return }
        keeper.run(["python3", script, "keep"], JSON.stringify(left), () => Qt.quit())
    }

    Run { id: keeper }
}
