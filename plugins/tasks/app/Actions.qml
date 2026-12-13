import QtQuick
import qs
import qs.kit
import "ActionRows.js" as Rows

// The projects' actions (#5013, lib/action_store.py): what a project needs run by hand, and how each one stands. Read
// with the tasks (shell.qml), and every 3 s while a command or a build runs, so its end shows; a Claude action's run is
// its task's, whose state the window has anyway. Their menu is ActionsMenu's.
Item {
    id: actions
    required property var app           // shell.qml: tasks, states
    required property var cli
    required property var toast
    property var all: []
    property string text: ""            // the last read as it came: the same again sets nothing
    // The ids just picked, shown as running: "run" until its command returns, then "read" until a read has come after it
    property var starting: ({})
    function mark(id, as) { const s = Object.assign({}, starting); if (as) s[id] = as; else delete s[id]; starting = s }
    // The ids whose run this window started: its end shows here (ActionsMenu.ended, #5050)
    property var here: ({})
    readonly property bool polling: all.some(a => a.kind !== "claude" && !!a.running)

    // A project's: its own, and the builds its tasks land in
    function forList(id) { return id ? all.filter(a => a.kind === "build" ? (a.lists || []).indexOf(id) >= 0 : a.list_id === id) : [] }
    function taskOf(a) { return a.kind === "claude" && a.number ? app.tasks.find(t => t.number === a.number) || null : null }
    function stand(a) {
        const t = taskOf(a), s = t ? app.states[t.id] || {} : null
        return Rows.stand(a, s ? { running: !!s.running, asks: !!s.ask } : null, !!starting[a.id],
                          at => at ? Regional.relative(new Date(at)) : "")        // UTC with its offset (#4709)
    }
    function rows(id, c) { return Rows.rows(forList(id), stand, n => Icons.map[n] !== undefined, { danger: c.danger, primary: c.primary }) }

    // One has ended, as its runner says (ActionsMenu.ended): nothing running from now on, not only once a read says so.
    // On a busy machine that took seconds, in which it showed as running and another run of it was dropped (#5079)
    property var over: ({})             // those ended since the read on its way began, which may still say running
    function ended(id) {
        delete here[id]
        over[id] = true
        if (starting[id]) mark(id, "")
        all = stopped(all)
        load()
    }
    function stopped(rows) { return rows.map(a => a.running && over[a.id] ? Object.assign({}, a, { running: null }) : a) }

    property bool loading: false
    property bool again: false          // asked for while one is on its way: that one may be from before it
    function load() {
        if (loading) { again = true; return }
        loading = true
        over = {}
        cli.run(["action", "--json"], (d, err, out) => {
            loading = false
            if (again) { again = false; Qt.callLater(load) }
            else for (const id in starting) if (starting[id] === "read") mark(id, "")
            if (!d || out === text) return
            text = out
            all = stopped(d.actions || [])
        })
    }
    // asked: the user said yes to its question. The command refuses one that asks without it, whatever is shown
    // here, and one changed since it was read: what runs is what the question showed
    // noFolder(): its project has none here to run in
    function run(a, listId, asked, noFolder) {
        if (starting[a.id] || stand(a).running) return
        mark(a.id, "run")
        delete over[a.id]
        here[a.id] = true           // before the answer: a short one has ended by then
        cli.run(["action", "--json", "--run", a.id, "--shown=" + Rows.shown(a)].concat(asked ? ["--yes"] : [], ["--", listId]), (d, err) => {
            mark(a.id, d && here[a.id] ? "read" : "")       // not when it has ended before this answer
            load()
            if (d) {
                if (d.number) { toast.show(a.name + " started: #" + d.number, { action: "Open", run: () => app.openNumber(d.number) }); app.started() }
                else if (here[a.id]) toast.show(a.name + " started")        // else its end shows already
                return
            }
            delete here[a.id]
            if (/has no folder/.test(err)) noFolder()
            else toast.show(err, { danger: true })
        })
    }
    // Polled only while the window or a task's own is open (shell.qml's reading, #4769): a hidden window starts no
    // python3 for it. Shown again, it reads at once, so a run that ended meanwhile shows
    property bool active: true
    onActiveChanged: if (active) load()
    Timer { interval: 3000; running: actions.active && actions.polling; repeat: true; onTriggered: actions.load() }
    // One added, or run elsewhere, changes no task file: the minute's read finds it
    Timer { interval: 60000; running: actions.active; repeat: true; onTriggered: if (!actions.polling) actions.load() }
}
