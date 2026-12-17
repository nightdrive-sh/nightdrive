import QtQuick
import qs.kit
import "ActionRows.js" as Rows

// A project's Actions menu (#5013): the button left of New task, ⇧A. A pick runs one, after its question when it asks
// first; one running, or that asks, opens where it is (a Claude action's task, a command's output in ActionResult); New
// action… plans one with Claude on a task of its own; Edit or remove… opens ActionForm. What shows as one ends is ended's.
Item {
    id: root
    anchors.fill: parent
    z: result.visible ? 1 : 0           // Show and Open come over a panel that is open, also one declared later (New task)
    required property QtObject c
    required property var app           // shell.qml: view, openNumber, focusMessage, askFolder, edits, started
    required property var cli
    required property var toast
    required property var actions       // Actions
    property string listId: ""
    property string listName: ""
    property Item anchor: null
    readonly property bool shown: menu.shown || editMenu.shown || ask.visible || form.visible || result.visible
    // Every row in sight: at the kit's 9 the New action… under two groups was scrolled away (as ProjectMenu's, #4516)
    readonly property int fitRows: Math.max(6, Math.floor((app.height - 168) / menu.rowHeight))
    signal closed()

    function open(item) {
        if (app.view.kind !== "list") return
        listId = app.view.id
        listName = app.view.name
        anchor = item
        actions.load()
        const list = actions.rows(listId, c)
        menu.hasOutput = list.some(r => !!r.aside)
        menu.open(anchor, list, -1)      // no row picked: the first may be a deploy
    }
    // An action that begins or ends while the menu is open shows there. The same rows in the same places all the same:
    // one come or gone would put another action under the pointer, or the keys. So does a row keep its output's button:
    // one that ended with nothing printed would lose it under a press, which would then run the action again
    function refresh() {
        if (!menu.shown) return
        const at = menu.current, now = actions.rows(listId, c)
        menu.items = menu.items.map(r => {
            const n = now.find(n => n.act === r.act && n.id === r.id) || r
            return r.aside && !n.aside ? Object.assign({}, n, { aside: r.aside }) : n
        })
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
        else {
            const s = actions.stand(a), t = actions.taskOf(a)
            if ((s.running || s.asks) && t) app.openNumber(t.number)
            else if (s.running && a.log) Qt.callLater(show, a.id)
            else if (s.running) toast.show(a.name + " is running")
            else if (a.confirm) Qt.callLater(() => ask.open(a))
            else run(a, false)
        }
    }
    // The output of an action's last run, by its id: a notification's Open too (`tasks result ID`), in a window just started
    function show(id) { result.open(id, () => true) }
    // One has ended (TasksIpc.actionEnded, from lib/action_end.py, #5050): its output opens by itself when that is what
    // it was run for and it was run from here, else a line says so. Never over something being written or another panel.
    // "seen" when the window is in front, so no notification tells it again
    function ended(e) {
        const front = app.visible && app.inFront
        const how = Rows.atEnd(e, { visible: app.visible, front: front, here: !!actions.here[e.id], busy: app.occupied(),
                                    follows: result.visible && result.actionId === e.id })
        actions.ended(e.id)
        if (how === "follows") result.read()
        else if (how === "toast") say(e)
        // Read first, and the user may have begun to write meanwhile
        else if (how === "panel") result.open(e.id, () => { if (app.occupied()) { say(e); return false } return true })
        return front ? "seen" : ""
    }
    function say(e) {
        toast.show(e.title, Object.assign({ danger: e.result === "failed" }, e.printed ? { action: "Show", run: () => show(e.id) } : {}))
    }
    // The panel's Run again: the menu may have been another project's since
    function runAgain(a) {
        const lists = a.kind === "build" ? a.lists || [] : [a.list_id]
        listId = lists.indexOf(app.view.id) >= 0 ? app.view.id : lists[0] || ""
        listName = (app.lists.find(l => l.id === listId) || {}).name || ""
        if (a.confirm) ask.open(a)
        else run(a, false)
    }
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
        property bool hasOutput: false      // as it opened: a hint come later could move the rows under the pointer
        hintKeys: hasOutput ? "→" : ""
        hint: hasOutput ? "Last output" : ""
        onPicked: item => root.pick(item)
        onAsidePicked: item => Qt.callLater(root.show, item.id)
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
    ActionResult {
        id: result
        c: root.c
        actions: root.actions
        toast: root.toast
        z: 1
        // The keys back to the panel it came over, if one is open: the window's own take none under a panel
        onClosed: if (focusBefore && root.app.covered()) focusBefore.forceActiveFocus(); else root.closed()
        onAgain: a => root.runAgain(a)
    }
    // Before one that asks first (a deploy to production): what it runs, and where
    AppConfirm {
        id: ask
        z: 2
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
            if (result.visible) result.forceActiveFocus()       // Run again's: back to the panel under it
            else root.closed()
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
