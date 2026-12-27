import QtQuick
import qs.kit
import "Status.js" as Status

// a, or Ask on a task's page (Jari, #3918): its rows from `cli.py ask --questions` (ask.py, so the menu and Claude's
// tasks_ask share them; the user's own from Edit… at the foot, AskEdit, #3930, #3980). Each row has a mode (#3980):
// - plan (Create plan, the first row, which was a button of the page's bar) and do start the task's work as Create
//   plan and Do task do (TaskRuns.start, with the row's key: its prompt after the task's); for one task only.
// - ask, a question (Still relevant?, Next step? …) about the task or the list's marked ones (#3928): a read-only turn
//   of the task's session (a new one in its project's folder when it has none), whose answer comes in its thread; a
//   change Claude proposes waits there with Allow and Deny.
// A project without a folder asks for one first. The kit's menu: typing narrows it, ↑ ↓ ⏎.
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: askFolder, started, editAsk, work (TaskRuns)
    required property var cli
    required property var toast
    property var tasks: []              // one, or the list's marked ones (Marks, #3928)
    property var questions: []
    readonly property bool shown: menu.shown
    signal closed()

    // Read again at each open too: `tasks ask --set-questions` from a shell changes them under the window
    function load() { cli.run(["ask", "--json", "--questions"], d => { if (d) questions = d }) }
    Component.onCompleted: load()

    // ts: a task, or several (the marked ones): a done one isn't asked about
    function open(anchor, ts) {
        ts = (Array.isArray(ts) ? ts : [ts]).filter(t => t)
        if (!ts.length) return
        const ready = ts.filter(t => !t.done)
        if (!ready.length) { toast.show(ts.length === 1 ? "#" + ts[0].number + " is done" : "They are all done"); return }
        tasks = ready
        // Several tasks: the questions alone, as the work starts one task at a time
        const rows = questions.filter(q => ready.length === 1 || (q.mode || "ask") === "ask")
        menu.open(anchor, rows.map(q => ({ text: q.title, key: q.key, mode: q.mode || "ask",
                                           glyph: q.glyph || "message-circle-question", detail: modeWord(q.mode) }))
                          .concat([{ text: "Edit…", key: "", glyph: "pencil", edit: true, line: rows.length > 0 }]))
        load()
    }
    // The quiet word at a row's right: which rows start the work rather than ask
    function modeWord(mode) { return mode === "plan" ? "plan" : mode === "do" ? "work" : "" }
    function ask(ts, key, title) {
        if (ts.length === 1) { askOne(ts[0], key, title); return }
        // Several in one call: those that can't be asked (working) are skipped, each with why (ask.py). A project
        // without a folder asks for one, as for one task, then its tasks are asked again
        cli.run(["ask", "--json", "--question", key].concat(ts.map(t => t.id)), (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            const byId = id => ts.find(x => x.id === id) || { id: id, number: id }
            const homeless = d.skipped.filter(s => /no folder/.test(s.why)).map(s => byId(s.task))
            const first = homeless[0]
            const again = first ? homeless.filter(t => t.list_id === first.list_id) : []
            // The same why once, after the tasks it holds for
            const whys = {}
            for (const s of d.skipped) if (!again.some(t => t.id === s.task)) (whys[s.why] = whys[s.why] || []).push("#" + byId(s.task).number)
            const skipped = Object.keys(whys).map(w => whys[w].join(", ") + ": " + w).join("; ")
            const asked = d.asked.map(r => "#" + r.number).join(", ")
            if (asked || skipped)
                toast.show((asked ? "Asked " + asked + ": " + title : "Nothing asked") + (skipped ? ". Skipped " + skipped : ""),
                           { danger: !asked })
            if (asked) app.started()
            if (again.length) app.askFolder(first.list_id, first.list, () => ask(again, key, title))
            else app.marks.drop(ts)     // those marked while it asked stay (#4767)
        })
    }
    function askOne(t, key, title) {
        cli.run(["ask", "--json", "--question", key, t.id], (d, err) => {
            if (d) {
                const r = d.asked[0]
                toast.show("Asked #" + r.number + ": " + title)
                app.started()
                return
            }
            if (/no folder/.test(err)) app.askFolder(t.list_id, t.list, () => askOne(t, key, title))
            else toast.show(err, { danger: true })
        })
    }

    AppMenu {
        id: menu
        c: root.c
        gone: Status.gone(root.tasks, root.app.tasks)
        title: root.tasks.length > 1 ? "Ask Claude about " + root.tasks.length + " tasks"
             : root.tasks.length ? "Ask Claude about #" + root.tasks[0].number : "Ask Claude"
        hint: root.tasks.length > 1 ? "Read only: a change it proposes waits for you"
                                    : "Questions only read; plan and work start its session"
        menuWidth: 320
        onPicked: item => {
            if (item.edit) Qt.callLater(root.app.editAsk)     // once the menu has given the keys back
            else if (item.mode === "plan" || item.mode === "do") root.app.work.start(item.mode, root.tasks[0], false, item.key)
            else root.ask(root.tasks, item.key, item.text)
        }
        onClosed: root.closed()
    }
}
