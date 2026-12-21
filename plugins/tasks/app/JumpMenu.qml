import QtQuick
import qs.kit
import "Status.js" as Status

// ⌘K: a jump to another project (Jari, #3881), the kit's menu in the window's middle: typing narrows it, ⏎ goes.
// The projects first, as that is what one jumps between, then the views. And New task's way to its project: n outside
// a project (Today, Upcoming…) asks for its project first, in the same menu with the projects alone, then its title
// (Jari, #3881). Split from shell.qml (#3932). Every project, those folded under More too (#3908): the pinned first, the archived last (#3945).
// A task's number typed goes to that task (#4143). Each row has its sidebar glyph: a project its own in its colour, a view
// its own, not the menu's default window for all (#4144).
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: sources, lists, view, openTask, pickSource
    required property var edits         // TaskEdits: add
    required property var toast
    property bool forNew: false
    property var draft: null            // New task from an Inbox message (#3955): handed on with the project picked
    readonly property bool shown: menu.shown
    // Opened from a message field (#5648): Esc gives the keys back to it, the text as it was (AppMenu's focusBefore),
    // so closed() waits for a pick, which goes elsewhere and gives them to the window
    property bool fromField: false
    signal closed()

    // A new task in the project named (`tasks new LIST`), else the open task's (on its page, whatever the view:
    // Jari, #3897), else the one on show, else the list a task goes in when none is named (cli.py: Tasks).
    // On a page it goes beside the task, not inside it: "Add a task inside" under its note does that.
    // d: a draft to start from (text dropped in, TextDrop, #4274)
    function newTask(name, d) {
        const n = (name || "").toLowerCase()
        const l = n ? app.lists.find(x => x.id.toLowerCase() === n || x.name.toLowerCase() === n) : null
        const h = here()
        if (n && !l) toast.show("No project called " + name + ": the new task goes in " + (h ? h.name : "Tasks"))
        if (l) edits.add("", l.id, l.name, d)
        else if (h) edits.add("", h.id, h.name, d)
        else if (n) edits.add("", "", "", d)    // a name that isn't a project: in Tasks, as the toast says
        else pickProject(d)
    }
    // The project a new task goes in without asking: the open task's, else the one on show; null: asked for
    function here() {
        const t = app.openTask
        return t ? { id: t.list_id, name: t.list } : app.view.kind === "list" ? app.view : null
    }
    // The projects not archived (#3945), or with archived those alone
    function projects(section, archived) {
        return Status.ordered(app.lists.filter(l => !!l.archived === !!archived))
            .map(l => ({ text: l.name, detail: l.open ? String(l.open) : "", id: l.id, section: section,
                         glyph: l.icon || "folder", tint: l.color || "" }))
    }
    // `tasks new [LIST] --inbox ID`: the message read first; its project asked for unless one is named
    function newFromInbox(id, name) {
        app.inbox.load(id, d => {
            const n = (name || "").toLowerCase()
            const l = n ? app.lists.find(x => x.id.toLowerCase() === n || x.name.toLowerCase() === n) : null
            if (l) edits.add("", l.id, l.name, d)
            else pickProject(d)
        })
    }
    function pickProject(d) {
        fromField = false
        draft = d || null
        forNew = true
        menu.open(null, projects("New task in"))
    }
    function jump() {
        fromField = TextKeys.typing(root.Window.activeFocusItem)
        forNew = false
        draft = null
        const views = app.sources.map((s, i) => ({ text: s.name, detail: s.count ? String(s.count) : "", index: i,
                                                  section: "Views", kind: s.kind, glyph: s.glyph })).filter(r => r.kind !== "list" && r.kind !== "more")
        menu.open(null, projects("Projects").concat(views, projects("Archived", true)))
    }
    // A number typed (4143 or #4143) finds that task, wherever it is, and ⏎ opens its page (Jari, #4143)
    function byNumber(q) {
        const m = forNew ? null : /^#?(\d+)$/.exec(q)
        const t = m ? app.tasks.find(x => x.number === Number(m[1])) : null
        return t ? [{ text: "#" + t.number + "  " + t.title, detail: t.list || "", number: t.number, section: "Task",
                      glyph: t.done ? "circle-check-big" : "circle" }] : []
    }

    AppMenu {
        id: menu
        c: root.c
        placeholder: root.forNew ? "Project for the new task" : "Go to a project or a task's number"
        menuWidth: 360
        typed: q => root.byNumber(q)
        onPicked: item => {
            // AppMenu closes before it tells the pick: the window's keys now, before the page or project changes
            if (root.fromField) { root.fromField = false; root.closed() }
            if (item.number) root.app.openNumber(item.number)
            else if (root.forNew) root.edits.add("", item.id, item.text, root.draft)
            else if (item.id) root.app.pinner.show(item.id)
            else root.app.pickSource(item.index)
        }
        onClosed: if (!root.fromField) root.closed()
    }
}
