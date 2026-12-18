import QtQuick
import Quickshell
import Quickshell.Io

// What the window shows, as lib/story.py gives it: the stories (`projects`), the open one's tree (`tree`: its files
// and folders in their order, flat, each with its depth) and the file picked in it. The tree is read again every few
// seconds (shell.qml's timer) and at once after a change made here or through `story` (its `ipc refresh`): Quickshell
// has no folder watcher. The open file itself is watched (StoryEditor.qml). Claude's drafts in the story are read
// with it (`drafts`, #4118).
Item {
    id: store
    // story.py by its path, run by python3 straight: the window's own saves needn't go through bin/story's refresh
    readonly property string py: Quickshell.shellDir + "/../lib/story.py"
    readonly property var command: ["python3", py]
    // The open story's commands: story.py -p NAME …
    readonly property var inProject: command.concat(["-p", project])

    property var projects: []               // { name, path, files, current, open }
    property string project: ""             // the open story's name
    property string path: ""                // its folder
    property var rows: []                   // { id, title, kind (file, group), depth, parent, children, doc }
    property string picked: ""              // the row the tree's keys are on, and the file open when it is a file
    property var drafts: []                 // Claude's drafts in the story (`drafts`): { id, title, file, line, … }
    readonly property bool draftsRead: drafter.raw !== ""     // until then none doesn't mean there are none
    property bool loaded: false
    property string error: ""
    readonly property var row: rows.find(r => r.id === picked) || null
    // What is written in: a file, or a group with a text of its own (its doc)
    readonly property var file: row && row.doc ? row : null

    // Groups folded in the tree (by id, for this window only): what is in them hides
    property var folded: ({})
    function fold(id, on) { const f = Object.assign({}, folded); if (on) f[id] = true; else delete f[id]; folded = f }
    readonly property var shown: {
        const byId = {}
        for (const r of rows) byId[r.id] = r
        return rows.filter(r => {
            for (let p = r.parent; p; p = byId[p] ? byId[p].parent : "") if (folded[p]) return false
            return true
        })
    }
    readonly property int index: shown.findIndex(r => r.id === picked)
    // A row picked inside a folded group (a file made or moved there): its groups unfolded
    function reveal(id) {
        const r = rows.find(x => x.id === id)
        let f = null
        for (let p = r ? r.parent : ""; p; p = (rows.find(x => x.id === p) || {}).parent || "")
            if (folded[p]) { f = f || Object.assign({}, folded); delete f[p] }
        if (f) folded = f
    }

    // A story picked: its tree read, and the file it had open last (projects' open) picked once it is
    function open(name, fileId) {
        if (name === project && !fileId) return
        flushRemember()                  // the story before's file, still waiting to be remembered
        project = name
        path = ""
        rows = []
        drafts = []
        drafter.raw = ""
        raw = ""
        const p = projects.find(q => q.name === name)
        picked = fileId || (p ? p.open : "") || ""
        refresh()
        remember()
    }
    // The story and file for next time (projects' current and open): once the picking stops, not a python per row j
    // and k go by, each writing the state over a prefs written meanwhile (#4795)
    function remember() { if (project) rememberer.restart() }
    function rememberNow() {
        rememberer.stop()
        if (project) Quickshell.execDetached(inProject.concat(["pick"], file ? [picked] : []))
    }
    function flushRemember() { if (rememberer.running) rememberNow() }
    Timer { id: rememberer; interval: 400; onTriggered: store.rememberNow() }
    function pick(id) { if (id === picked) return; picked = id; if (file) remember() }
    function step(d) { if (shown.length) pick(shown[Math.max(0, Math.min(shown.length - 1, (index < 0 ? 0 : index) + d))].id) }
    function pickAt(i) { if (shown.length) pick(shown[Math.max(0, Math.min(shown.length - 1, i))].id) }

    function refresh() {
        if (project) { if (!lister.running) lister.running = true; else again = true }
        if (!projector.running) projector.running = true
        if (project && !drafter.running) drafter.running = true
    }
    property bool again: false
    property string raw: ""                 // the last tree's JSON as it came: the same again changes nothing
    // After a change here: the row to pick once the tree has it (a file made, renamed or moved)
    function follow(id) { picked = id; raw = ""; refresh(); remember() }

    Process {
        id: projector
        command: store.command.concat(["projects", "--json"])
        stdout: StdioCollector {
            onStreamFinished: {
                try { store.projects = JSON.parse(text) } catch (e) { return }
                // None open yet: the one the window had last, else the first
                if (!store.project && store.projects.length) {
                    const cur = store.projects.find(p => p.current) || store.projects[0]
                    store.open(cur.name)
                }
                if (!store.projects.length) store.loaded = true
            }
        }
    }

    Process {
        id: lister
        command: store.inProject.concat(["tree", "--json"])
        stdout: StdioCollector {
            onStreamFinished: {
                if (store.again || !store.project) return
                if (text === store.raw) return
                store.raw = text
                try {
                    const r = JSON.parse(text)
                    if (r.project !== store.project) return
                    store.rows = r.rows
                    store.path = r.path
                    store.reveal(store.picked)
                    store.error = ""
                } catch (e) {
                    store.error = "The story couldn't be read: " + e
                }
                store.loaded = true
                // Nothing picked, or the one picked gone (trashed, renamed elsewhere): the first file
                if (!store.row) {
                    const first = store.rows.find(r => r.doc)
                    store.picked = first ? first.id : ""
                }
            }
        }
        stderr: StdioCollector { onStreamFinished: if (text.trim() && store.project) store.error = text.trim().split("\n").pop() }
        onExited: if (store.again) { store.again = false; running = true }
    }

    // The drafts, read with the tree: which file a draft's id in Claude's reply opens (shell.qml's openDraft)
    Process {
        id: drafter
        property string raw: ""
        command: store.inProject.concat(["drafts", "--json"])
        stdout: StdioCollector {
            onStreamFinished: {
                if (text === drafter.raw) return
                drafter.raw = text
                try { store.drafts = JSON.parse(text) } catch (e) {}
            }
        }
    }

    Component.onCompleted: refresh()
}
