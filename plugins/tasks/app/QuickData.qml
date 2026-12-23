import QtQuick
import Quickshell
import Quickshell.Io

// Quick tasks (lib/quick.py, #4488): notifications put off with Later, and the open steps of the user's own. Read from
// the file every change rewrites (quick.json in Tasks' state folder) with a watch, not by running the list: a list
// reads every task for the steps. The first read runs it once, which writes the file. A step of a task due later has
// its until, and stays out until the clock passes it, as in Needs you (#4487).
Item {
    id: root
    required property var cli
    required property var undos         // UndoSteps: a clear goes in ⌘Z and its toast says Undo
    property string now: ""             // the window's "YYYY-MM-DDTHH:MM"
    property var all: []
    readonly property var rows: all.filter(r => !r.until || r.until <= now)
    property int current: -1            // the keys' row in the view, -1 for none (as the list's, #4156)
    // Its row's id: the pick stays on it when others come or go above it, as the list's (ListKeys.repick, #4766)
    property string pickedId: ""
    function notePicked() { const r = rows[current]; pickedId = r ? r.id : "" }
    onCurrentChanged: notePicked()
    onRowsChanged: {
        const i = pickedId ? rows.findIndex(r => r.id === pickedId) : -1
        current = i >= 0 ? i : Math.min(current, rows.length - 1)
        notePicked()
    }
    function picked() { return rows[current] || null }
    function move(n) { current = Math.max(0, Math.min(rows.length - 1, current + n)) }
    readonly property string path: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                                   + "/nightdrive/tasks/quick.json"

    // A row or a project is dragged: the sidebar's count of these would replace its rows (Reads.held, #4766)
    property bool held: false
    property string late: ""
    onHeldChanged: if (!held) Qt.callLater(resume)
    function resume() { if (late && !held) { const t = late; late = ""; take(t) } }

    function take(text) {
        if (held) { late = text; return }
        try {
            const d = JSON.parse(text)
            all = Array.isArray(d.rows) ? d.rows : []
        } catch (e) {}
    }
    // reload: the list's write made the folder if it was missing, which the watch needs to have been there (#4515)
    Component.onCompleted: cli.run(["quick", "list", "--json", "--all"], d => { if (d) all = d.rows || []; file.reload() })

    FileView {
        id: file
        path: root.path
        watchChanges: true
        onFileChanged: reload()
        onLoaded: root.take(text())
    }

    // Opening alone doesn't clear it (decision 4): a step opens its task here, the rest through `tasks quick open`
    function open(r, openNumber) {
        if (r.kind === "step" && r.task && r.task.number) { openNumber(r.task.number); return }
        cli.run(["quick", "open", "--json", r.id], (d, err) => { if (!d) undos.toast.show(err, { danger: true }) })
    }
    // toast: the window's it was pressed in, when that is a task's own
    function run(r, toast) {
        const says = toast || undos.toast
        cli.run(["quick", "run", "--json", r.id], (d, err) => {
            if (!d) says.show(err, { danger: true })
            else says.show("Running in a terminal: success clears it")
        })
    }
    function clear(r) {
        all = all.filter(x => x.id !== r.id)        // gone at once; the file's next read says the same
        cli.run(["quick", "done", "--json", r.id], (d, err) => undos.took(d, err, x => "Cleared " + (x.title || "it")))
    }
}
