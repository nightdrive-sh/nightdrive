import QtQuick
import "Status.js" as Status

// The conversations read so far, by task id, so a task's page shows its own at once and reads it again behind it
// (#3956). A click on the sessions bar opens a task whose thread took ~0.15 s to read (0.5 s behind a read of every
// list), with the pane empty meanwhile; the bar's tasks are read ahead, here, and again when their turn starts or ends.
// Needs you's first rows too (#5060): that is where a page is opened from most, to see what a session said.
// The last few only: a long conversation is big.
Item {
    id: cache
    required property var app           // shell.qml: tasks, sessions (the bar's), runs (by session)
    readonly property int kept: 16
    readonly property int needsAhead: 8      // Needs you's first rows read ahead, beside the bar's
    property var threads: ({})
    property var readAt: ({})           // task id: its run's `at` when its thread was read
    property var reading: ({})          // task id: read ahead now, not asked again meanwhile

    function get(id) { return threads[id] || null }
    function keep(id, lines) {
        const t = Object.assign({}, threads)
        delete t[id]                    // to the end: the oldest go first
        t[id] = lines
        const ids = Object.keys(t)
        if (ids.length > kept) delete t[ids[0]]
        threads = t
        const r = app.tasks.find(x => x.id === id)
        readAt[id] = r ? ((app.runs[r.session] || {}).at || 0) : 0
    }

    // The bar's tasks with a session and Needs you's first ones: read when not here yet, or their run has moved on since
    function ahead() {
        const bar = (app.sessions || []).map(s => Number(s.task || 0)).filter(n => n)
            .map(n => app.tasks.find(x => x.number === n)).filter(t => t)
        const needs = Status.shown({ kind: "needs" }, app.tasks, app.states, app.today, app.now, app.lists).slice(0, needsAhead)
        // Fewer than are kept, each once: one more would put out another read ahead, which would be read again, and so on
        const ahead = bar.concat(needs).filter((t, i, all) => t.session && all.indexOf(t) === i).slice(0, kept - 4)
        ahead.forEach(t => {
            if (reading[t.id]) return
            const at = (app.runs[t.session] || {}).at || 0
            if (threads[t.id] && readAt[t.id] === at) return
            reading[t.id] = true
            // Its own queue: the open page's read (shell.qml threadCli) never waits behind these
            reader.run(["thread", "--json", t.id], d => {
                delete reading[t.id]
                if (d) keep(t.id, d.thread)
            })
        })
    }
    Connections {
        target: cache.app
        // A poll the same as the last sets nothing (#3957): the bar's sessions may come before the tasks are read
        function onSessionsChanged() { cache.ahead() }
        function onRunsChanged() { cache.ahead() }
        function onTasksChanged() { cache.ahead() }
    }
    Cli { id: reader }
}
