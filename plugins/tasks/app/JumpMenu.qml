import QtQuick
import qs.kit

// ⌘K: a jump to another project (Jari, #3881), the kit's menu in the window's middle: typing narrows it, ⏎ goes.
// The projects first, as that is what one jumps between, then the views. And New task's way to its project: n outside
// a project (Today, Upcoming…) asks for its project first, in the same menu with the projects alone, then its title
// (Jari, #3881). Split from shell.qml (#3932).
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: sources, lists, view, openTask, pickSource
    required property var edits         // TaskEdits: add
    required property var toast
    property bool forNew: false
    readonly property bool shown: menu.shown
    signal closed()

    // A new task in the project named (`tasks new LIST`), else the open task's (on its page, whatever the view:
    // Jari, #3897), else the one on show, else the list a task goes in when none is named (cli.py: Tasks).
    // On a page it goes beside the task, not inside it: "Add a task inside" under its note does that
    function newTask(name) {
        const n = (name || "").toLowerCase()
        const l = n ? app.lists.find(x => x.id.toLowerCase() === n || x.name.toLowerCase() === n) : null
        const t = app.openTask
        const here = t ? { id: t.list_id, name: t.list } : app.view.kind === "list" ? app.view : null
        if (n && !l) toast.show("No project called " + name + ": the new task goes in " + (here ? here.name : "Tasks"))
        if (l) edits.add("", l.id, l.name)
        else if (here) edits.add("", here.id, here.name)
        else if (n) edits.add("", "", "")       // a name that isn't a project: in Tasks, as the toast says
        else pickProject()
    }
    function pickProject() {
        forNew = true
        menu.open(null, app.sources.map((s, i) => ({ text: s.name, detail: s.count ? String(s.count) : "", index: i,
                                                     section: "New task in", list: s.kind === "list" })).filter(r => r.list))
    }
    function jump() {
        forNew = false
        const rows = app.sources.map((s, i) => ({ text: s.name, detail: s.count ? String(s.count) : "", index: i,
                                                 section: s.kind === "list" ? "Projects" : "Views", list: s.kind === "list" }))
        menu.open(null, rows.filter(r => r.list).concat(rows.filter(r => !r.list)))
    }

    AppMenu {
        id: menu
        c: root.c
        placeholder: root.forNew ? "Project for the new task" : "Go to a project"
        menuWidth: 360
        onPicked: item => {
            const s = root.app.sources[item.index]
            if (root.forNew) root.edits.add("", s.id, s.name); else root.app.pickSource(item.index)
        }
        onClosed: root.closed()
    }
}
