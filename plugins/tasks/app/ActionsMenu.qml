import QtQuick
import qs.kit
import "ActionRows.js" as Rows
import "FileUrl.js" as FileUrl

// A project's Actions menu (#5013): the button left of New task, ⇧A. A pick runs one, after its question when it asks
// first; one running, or that asks, opens where it is (a Claude action's task, a command's log); New action… plans one
// with Claude on a task of its own; Edit or remove… opens ActionForm.
Item {
    id: root
    anchors.fill: parent
    required property QtObject c
    required property var app           // shell.qml: view, openNumber, focusMessage, askFolder, edits, started
    required property var cli
    required property var toast
    required property var actions       // Actions
    property string listId: ""
    property string listName: ""
    property Item anchor: null
    readonly property bool shown: menu.shown || editMenu.shown || ask.visible || form.visible
    // Every row in sight: at the kit's 9 the New action… under two groups was scrolled away (as ProjectMenu's, #4516)
    readonly property int fitRows: Math.max(6, Math.floor((app.height - 124) / menu.rowHeight))
    signal closed()

    function open(item) {
        if (app.view.kind !== "list") return
        listId = app.view.id
        listName = app.view.name
        anchor = item
        actions.load()
        menu.open(anchor, actions.rows(listId, c), -1)      // no row picked: the first may be a deploy
    }
    // An action that begins or ends while the menu is open shows there. The same rows in the same places all the same:
    // a log's row come or gone would put another action under the pointer, or the keys
    function refresh() {
        if (!menu.shown) return
        const at = menu.current, now = actions.rows(listId, c)
        menu.items = menu.items.map(r => now.find(n => n.act === r.act && n.id === r.id) || r)
        menu.current = at
    }
    Connections {
        target: root.actions
        function onAllChanged() { root.refresh() }
    }

    function pick(item) {
        const a = item.action
        if (item.act === "new") startNew()
        else if (item.act === "edit") Qt.callLater(pickEdit)
        else if (item.act === "log") openLog(a)
        else {
            const s = actions.stand(a), t = actions.taskOf(a)
            if ((s.running || s.asks) && t) app.openNumber(t.number)
            else if (s.running && a.log) openLog(a)
            else if (s.running) toast.show(a.name + " is running")
            else if (a.confirm) Qt.callLater(() => ask.open(a))
            else run(a, false)
        }
    }
    function openLog(a) { Qt.openUrlExternally(FileUrl.fromPath(a.log)) }
    function run(a, asked) {
        const id = listId, name = listName
        // The folder asked for is the question's own answer to come: one that asks was said yes to already
        actions.run(a, id, asked, () => app.askFolder(id, name, () => actions.run(a, id, asked, () => {}),
                                                      a.name + " runs in " + name + "'s folder, which has none on this computer yet"))
    }
    // Its task's page opens as soon as the window has read it
    property bool making: false
    function startNew() {
        if (making) return
        making = true
        const id = listId, name = listName
        toast.show("Starting Claude…", { busy: true })
        cli.run(["action", "--json", "--new", "--", id], (d, err) => {
            making = false
            if (!d) {
                if (/has no folder/.test(err)) { toast.hide(); app.askFolder(id, name, () => { listId = id; listName = name; startNew() }) }
                else toast.show(err, { danger: true })
                return
            }
            toast.hide()
            app.edits.openAdded(d, () => app.focusMessage())     // in its conversation, on a narrow page too
            app.started()
        })
    }

    function pickEdit() {
        editMenu.open(anchor, Rows.ordered(actions.forList(listId)).map(a => ({ text: a.name, action: a, section: a.group || "",
            glyph: "pencil", detail: a.kind === "command" ? "" : a.kind === "claude" ? "Claude" : "build" })))
    }
    // A change kept, with its undo: the token is the actions' own (lib/action_store.py), not a task's for ⌘Z
    property bool changing: false
    function change(args, said) {
        if (changing) return
        changing = true
        cli.run(["action", "--json"].concat(args), (d, err) => {
            changing = false
            actions.load()
            if (!d) { toast.show(err, { danger: true }); return }
            form.close()
            toast.show(said, { action: "Undo", run: () => cli.run(["action", "--json", "--undo=" + d.undo], (u, e) => {
                actions.load()
                toast.show(u ? "Undone" : e, { danger: !u })
            }) })
        })
    }

    AppMenu {
        id: menu
        c: root.c
        offsetX: 0
        menuWidth: 400
        maxRows: root.fitRows
        search: root.actions.forList(root.listId).length > 8
        onPicked: item => root.pick(item)
        onClosed: root.closed()
    }
    AppMenu {
        id: editMenu
        c: root.c
        title: "Edit or remove"
        offsetX: 0
        menuWidth: 400
        maxRows: root.fitRows
        search: false
        onPicked: item => Qt.callLater(() => form.open(item.action))
        onClosed: root.closed()
    }
    // Before one that asks first (a deploy to production): what it runs, and where
    AppConfirm {
        id: ask
        property var what: null
        c: root.c
        visible: false
        action: "Run"
        glyph: "play"
        function open(a) {
            what = a
            question = "Run " + a.name + "?"
            detail = (a.command || a.instruction) + (a.dir ? "\n\nIn " + a.dir.replace(/^\/home\/[^/]+/, "~") : "")
            visible = true
        }
        onAnswered: ok => {
            const a = what
            visible = false
            what = null
            root.closed()
            if (ok && a) root.run(a, true)
        }
    }
    ActionForm {
        id: form
        c: root.c
        onClosed: root.closed()
        onSaved: (a, changes) => root.change(["--edit", a.id].concat(changes, ["--", root.listId]), "Saved " + a.name)
        onRemoved: a => root.change(["--remove", a.id, "--", root.listId], "Removed " + a.name)
    }
}
