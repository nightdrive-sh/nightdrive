import QtQuick
import qs.kit

// The projects' (lists') changes in the window (#3874, as the old window's ListActions): New list (N, the + by the
// sidebar's PROJECTS) and Rename (r F2 in the sidebar) ask for a name, Delete (d in the sidebar) asks first when the
// list has tasks, which go to the trash with it. Each runs the command Claude's tools and `tasks` run (lib/lists.py),
// and its Undo, in the toast and ⌘Z, is theirs too (cli.py restore): UndoSteps picks the list again where it comes back.
Item {
    id: root
    anchors.fill: parent
    required property var c
    required property var app           // the window: tasks, load(), keepList()
    required property var cli
    required property var toast
    required property var undos
    required property var ask
    property Item behind: null
    readonly property bool busy: confirm.visible

    function create() {
        ask.open("New project", "A list of its own: tasks go in it, and Claude works in its folder.", "",
                 name => change(["list-new", "--json", "--", name], d => "Made " + d.name))
    }
    function rename(list) {
        if (!list || list.kind !== "list") return
        ask.open("Rename " + list.name, "", list.name, name => {
            if (name !== list.name) change(["list-rename", "--json", "--", list.id, name], d => "Renamed to " + d.name)
        }, "Save")
    }
    // An empty list goes at once (Undo brings it back); one with tasks asks first, saying how many
    property var removing: null
    function remove(list) {
        if (!list || list.kind !== "list") return
        const tasks = app.tasks.filter(t => t.list_id === list.id)
        if (!tasks.length) { removeNow(list); return }
        const open = tasks.filter(t => !t.done).length
        confirm.question = "Delete " + list.name + "?"
        confirm.detail = (tasks.length === 1 ? "Its task goes" : "Its " + tasks.length + " tasks" + (open < tasks.length ? " (" + open + " open)" : "") + " go")
                       + " to the trash with it. Undo brings the list back as it was."
        removing = list
    }
    function removeNow(list) {
        change(["list-remove", "--json", "--with-tasks", "--", list.id],
               d => "Deleted " + d.name + (d.tasks ? " and its " + (d.tasks === 1 ? "task" : d.tasks + " tasks") : ""))
    }

    // said: the toast's words from cli.py's answer. The list made or renamed is picked once the window has read again
    function change(args, said) {
        cli.run(args, (d, err) => {
            if (!d) { toast.show(err, { danger: true }); return }
            app.keepList(d.id)
            app.load()
            undos.push({ sid: d.undo, id: "", list: d.id }, said(d))
        })
    }

    AppConfirm {
        id: confirm
        c: root.c
        behind: root.behind
        visible: root.removing !== null
        action: "Delete"
        onAnswered: ok => {
            const list = root.removing
            root.removing = null
            if (ok) root.removeNow(list)
            root.app.keysBack()
        }
    }
}
