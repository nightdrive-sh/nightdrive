import QtQuick

// x and p (#4125), as Files cuts and pastes: x cuts the picked task, or the marked ones, or the task whose page is
// open (in its own window too); p moves them into the project on show, or inside the task whose page is open. A new x takes the place of the
// cut before, Esc in the list lets it go, and a paste uses it up. The cut tasks' rows are faded where they show.
// The move is TaskEdits' (each: cli.py edit --list / --parent, one toast and one ⌘Z step), moveInto here, which a
// drag to a project in the sidebar uses too (TaskDrag: the marked tasks, when the dragged one is among them, #4857). A task moves with the tasks inside it: left behind, a plan's steps would
// be rows of their own in the old project. Today, Upcoming and the other views aren't a place a task is in, as the
// drag's sidebar takes only projects, so p there says where it pastes instead.
QtObject {
    id: root
    required property var app           // the window: tasks, view, openTask, marks, picked()
    required property var edits         // TaskEdits: each()
    required property var toast
    // A task's own window (TaskWindow) cuts and pastes with the main window's cut: the one cut there is pasted here
    property var shared: null           // the main window's CutTasks
    property var own: ({})
    readonly property var ids: shared ? shared.ids : own     // {task id: true}, the last cut
    function keep(m) { if (shared) shared.own = m; else own = m }
    readonly property var tasks: app.tasks.filter(t => ids[t.id] === true)
    readonly property int count: Object.keys(ids).length

    function has(t) { return !!t && ids[t.id] === true }
    function num(t) { return "#" + (t.number || "") }
    function named(ts) { return ts.length === 1 ? num(ts[0]) : ts.length + " tasks" }

    // x: on a page its task; in the list the marked ones (let go then, as Files does), else the picked one
    function cut(task) {
        const ts = !app.openTask && app.marks.count ? app.marks.tasks : task ? [task] : []
        if (!ts.length) { toast.show("No task to cut: pick one, or mark some"); return }
        const m = {}
        for (const t of ts) m[t.id] = true
        keep(m)
        app.marks.clear()
        toast.show("Cut " + named(ts) + " — p moves " + (ts.length === 1 ? "it" : "them")
                   + " into a project, or inside the task whose page is open")
    }
    // Esc: false when there was nothing to let go, so the key goes on
    function clear() {
        if (!count) return false
        keep({})
        toast.show("Let go of the cut")
        return true
    }

    // The task's own tasks inside, at any depth (as Status.openInside, done ones too)
    function inside(t) {
        const out = [], seen = {}
        let level = [t.id]
        seen[t.id] = true
        while (level.length) {
            const next = []
            for (const x of app.tasks) if (x.parent && level.indexOf(x.parent) >= 0 && !seen[x.id]) {
                seen[x.id] = true
                next.push(x.id)
                out.push(x)
            }
            level = next
        }
        return out
    }
    // Is t inside a cut task (at any depth), or a cut task itself? A loop in the files mustn't hang it
    function underCut(t) {
        const byId = {}
        for (const x of app.tasks) byId[x.id] = x
        for (let at = t, n = 0; at && n < 50; at = byId[at.parent], n++) if (ids[at.id]) return true
        return false
    }

    // p: into the project on show, or inside the open task
    function paste() {
        const ts = tasks
        if (!count) { toast.show("Nothing cut: x cuts the picked task, or the marked ones"); return }
        if (!ts.length) { keep({}); toast.show("The cut tasks are gone"); return }
        const page = app.openTask
        const view = app.view
        if (!page && view.kind !== "list") {
            toast.show("p moves the cut tasks into a project, or inside a task on its page: " + (view.name || "this view")
                       + " isn't a project")
            return
        }
        // A task can't go inside itself or a task inside it (cli.py refuses it too)
        if (page && underCut(page)) {
            toast.show("Can't move " + num(page) + " inside itself or a task inside it", { danger: true })
            return
        }
        keep({})
        moveInto(ts, page, page ? page.list_id : view.id, view.name)
    }
    // ts into the project listId (listName), or inside the task page: p's paste, and the marked tasks dragged onto a
    // project in the sidebar (TaskDrag, #4857). Each keeps its place in the order (lib/order.py's key goes with the
    // file), and all of it is one ⌘Z step (TaskEdits.each)
    function moveInto(ts, page, listId, listName) {
        // Those moved with the task they are in go with it, staying inside it
        const under = {}
        for (const u of ts) for (const x of inside(u)) under[x.id] = true
        const tops = ts.filter(t => !under[t.id])
        const args = {}, order = []
        const add = (t, a) => { if (!args[t.id]) order.push(t); args[t.id] = (args[t.id] || []).concat(a) }
        for (const t of tops) {
            const a = []
            if (page && t.parent !== page.id) a.push("--parent=" + page.id)
            if (!page && t.parent) a.push("--parent=")        // into the project: a task of its own there
            if (t.list_id !== listId) a.push("--list=" + listId)
            if (a.length) add(t, a)
            for (const x of inside(t)) if (x.list_id !== listId) add(x, ["--list=" + listId])
        }
        const where = page ? "inside " + num(page) : "to " + (listName || "the project")
        if (!order.length) { toast.show(named(tops) + (tops.length === 1 ? " is " : " are ") + "there already"); return }
        // Into a project, the rows go there at once (#4940), those inside a moved one staying inside it; inside a task,
        // the read after shows it
        const to = {}
        if (!page) for (const t of order) to[t.id] = Object.assign({ list_id: listId, list: listName || t.list },
                                                                   under[t.id] ? {} : { parent: "" })
        edits.each(order, t => ["edit"].concat(args[t.id]), () => "Moved " + named(tops) + " " + where,
                   page ? null : to, k => "Moving " + k + "…")
    }
}
