import QtQuick
import Quickshell
import Quickshell.Io

// What the window shows, as lib/story.py gives it: the stories (`projects`), the open one's tree (`tree`: its files
// and folders in their order, flat, each with its depth) and the file picked in it. The tree is read again every few
// seconds (shell.qml's timer) and at once after a change made here or through `story` (its `ipc refresh`): Quickshell
// has no folder watcher. The open file itself is watched (StoryEditor.qml).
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
    property var rows: []                   // { id, title, kind, depth, parent, children }
    property string picked: ""              // the row the tree's keys are on, and the file open when it is a file
    property bool loaded: false
    property string error: ""
    readonly property int index: rows.findIndex(r => r.id === picked)
    readonly property var row: index >= 0 ? rows[index] : null
    readonly property var file: row && row.kind === "file" ? row : null

    // A story picked: its tree read, and the file it had open last (projects' open) picked once it is
    function open(name, fileId) {
        if (name === project && !fileId) return
        project = name
        path = ""
        rows = []
        raw = ""
        const p = projects.find(q => q.name === name)
        picked = fileId || (p ? p.open : "") || ""
        refresh()
        remember()
    }
    // The story and file for next time (projects' current and open)
    function remember() {
        if (project) Quickshell.execDetached(inProject.concat(["pick"], file ? [picked] : []))
    }
    function pick(id) { if (id === picked) return; picked = id; if (file) remember() }
    function step(d) { if (rows.length) pick(rows[Math.max(0, Math.min(rows.length - 1, (index < 0 ? 0 : index) + d))].id) }

    function refresh() {
        if (project) { if (!lister.running) lister.running = true; else again = true }
        if (!projector.running) projector.running = true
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
                    store.error = ""
                } catch (e) {
                    store.error = "The story couldn't be read: " + e
                }
                store.loaded = true
                // Nothing picked, or the one picked gone (trashed, renamed elsewhere): the first file
                if (store.index < 0) {
                    const first = store.rows.find(r => r.kind === "file")
                    store.picked = first ? first.id : ""
                }
            }
        }
        stderr: StdioCollector { onStreamFinished: if (text.trim() && store.project) store.error = text.trim().split("\n").pop() }
        onExited: if (store.again) { store.again = false; running = true }
    }

    Component.onCompleted: refresh()
}
