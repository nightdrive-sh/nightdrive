import QtQuick
import Quickshell
import qs.kit

// Where Story is, kept over a restart, an update and a crash (the kit's AppPlace, #5906): the story, the row picked in
// its tree, the groups folded and the tree's scroll, the cursor and scroll in the text, and which pane had the keys.
// After the user closed the window only the story and its row stay (its file at its end, as any start has it).
// Over a reload (a task landing in the checkout) also what isn't done yet: it ends a save under way, so the text not in
// its file yet is saved by the new window, which closes once it is if the old one was closing (#5080).
Scope {
    id: root
    required property var win            // shell.qml's window
    required property var store          // Store
    required property var editor         // StoryEditor
    required property var tree           // TreeSidebar
    required property var panes          // Panes
    required property var claude         // StoryClaude

    readonly property var ed: editor.editor                 // the kit's MarkdownEditor
    readonly property bool live: place.live
    property var kept: null
    property bool begun: false                              // its story is being opened

    // own: the user's close, not a restart. The first one holds
    property string how: ""
    function going(own) {
        if (how) return
        how = own ? "close" : "leave"
        if (own) place.close(); else place.leave()
    }

    KeepScroll {
        id: treeScroll
        view: root.tree.view
        ids: root.store.shown.map(r => r.id)
        of: root.store.project
    }

    AppPlace {
        id: place
        name: "story"
        wait: true
        rest: ({ project: root.store.project, picked: root.store.picked })
        state: {
            const e = root.ed, p = root.panes
            return {
                project: root.store.project, picked: root.store.picked, folded: Object.keys(root.store.folded),
                list: treeScroll.place, tree: p.treeWanted, at: p.at, side: p.side, from: p.from,
                note: e.open ? e.fileId : "", cursor: e.open ? e.cursor : 0, y: root.y >= 0 ? root.y : e.open ? Math.round(e.scrollY) : 0
            }
        }
        more: ({ closing: root.how, unsaved: root.editor.unsaved })
        onLoaded: k => {
            if (!k) { done(); return }
            if (k.unsaved) root.editor.putBack(k.unsaved)
            if (k.closing) { root.win.quit(k.closing === "leave"); return }
            if (!k.project) { done(); return }
            root.kept = k
            if (root.store.projects.length) root.begin()
        }
    }

    // The stories have been read: the kept one is opened before the store opens its own. Not when another was asked for
    // already (`story show`), nor one that is gone
    function begin() {
        if (!kept || begun || live) return
        begun = true
        if (store.project || !store.projects.some(p => p.name === kept.project)) { finish(); return }
        const folded = {}
        for (const id of kept.folded || []) folded[id] = true
        store.folded = folded
        if (kept.tree === false) panes.treeWanted = false
        store.open(kept.project, kept.picked)
        treeScroll.resume(kept.list)
    }
    Connections {
        target: root.store
        enabled: root.kept !== null && !root.live
        function onProjectsChanged() { root.begin() }
        function onPickedChanged() { Qt.callLater(root.check) }
        function onLoadedChanged() { Qt.callLater(root.check) }
    }
    // The row gone meanwhile (the store picks the first file), or another picked or asked for: that is where the user is
    function check() {
        if (live || !begun) return
        if (store.project !== kept.project || kept.picked && store.picked !== kept.picked) { treeScroll.held = null; finish() }
        else if (store.loaded && (!kept.note || !store.file)) { toKeys(); finish() }
    }
    // The text is in the editor once its file has been read; load() names the file first, then sets the text
    Connections {
        target: root.ed
        enabled: root.kept !== null && !root.live
        function onFileIdChanged() { Qt.callLater(root.text) }
    }
    function text() {
        if (live || !begun || !ed.open || ed.fileId !== kept.picked && ed.fileId !== kept.note) return
        if (ed.fileId === kept.note) {
            ed.moveTo(kept.cursor || 0)
            y = kept.y || 0
            putY()
            settle.restart()
        }
        toKeys()
        finish()
    }

    // The text's scroll, held a moment: the window gets its size from the compositor then, and the lines wrap anew
    property int y: -1
    function putY() { if (y >= 0) ed.scroll(y - ed.scrollY) }
    Timer { id: settle; interval: 1500; onTriggered: root.y = -1 }
    Connections {
        target: root.ed
        enabled: root.y >= 0
        function onWidthChanged() { Qt.callLater(root.putY) }
        function onHeightChanged() { Qt.callLater(root.putY) }
        function onFileIdChanged() { root.y = -1 }
        function onTextChanged() { root.y = -1 }            // written in already
    }

    function toKeys() {
        if (!kept.at) return
        panes.side = kept.side || "tree"
        if (kept.at === "text" && store.file) win.toText()
        else if (kept.at === "claude") { panes.go("claude"); claude.focusField() }
        panes.from = kept.from || "tree"
    }
    function finish() { if (!live) place.done() }
    // The story can't be read: kept as it was, a moment after
    Timer { interval: 5000; running: root.kept !== null && !root.live; onTriggered: root.finish() }
}
