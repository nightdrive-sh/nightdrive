import QtQuick
import qs.kit

// a, or Ask on a task's page (Jari, #3918): ready questions to Claude about the task (Still relevant?, Next step?
// …), from `cli.py ask --questions` (ask.py, so the menu and Claude's tasks_ask share them; the user's own from
// Settings, #3930, which sets questions on each change). A pick is a read-only turn of the task's session (a new one
// in its project's folder when it has none): the answer comes in its thread, and a change Claude proposes waits there
// with Allow and Deny. A project without a folder asks for one first. Edit questions… at the foot opens Settings.
// The kit's menu: typing narrows it, ↑ ↓ ⏎.
Item {
    id: root
    required property QtObject c
    required property var app           // shell.qml: askFolder, started, openSettings
    required property var cli
    required property var toast
    property var task: null
    property var questions: []
    readonly property bool shown: menu.shown
    signal closed()

    // Read again at each open too: `tasks ask --set-questions` from a shell changes them under the window
    function load() { cli.run(["ask", "--json", "--questions"], d => { if (d) questions = d }) }
    Component.onCompleted: load()

    function open(anchor, t) {
        if (!t) return
        if (t.done) { toast.show("#" + t.number + " is done"); return }
        task = t
        menu.open(anchor, questions.map(q => ({ text: q.title, key: q.key, glyph: q.glyph || "message-circle-question" }))
                          .concat([{ text: "Edit questions…", key: "", glyph: "settings", settings: true }]))
        load()
    }
    function ask(t, key, title) {
        cli.run(["ask", "--json", "--question", key, t.id], (d, err) => {
            if (d) {
                const r = d.asked[0]
                toast.show("Asked #" + r.number + ": " + title)
                app.started()
                return
            }
            if (/no folder/.test(err)) app.askFolder(t.list_id, t.list, () => ask(t, key, title))
            else toast.show(err, { danger: true })
        })
    }

    AppMenu {
        id: menu
        c: root.c
        title: root.task ? "Ask Claude about #" + root.task.number : "Ask Claude"
        hint: "Read only: a change it proposes waits for you"
        menuWidth: 300
        onPicked: item => {
            if (item.settings) Qt.callLater(root.app.openSettings)     // once the menu has given the keys back
            else root.ask(root.task, item.key, item.text)
        }
        onClosed: root.closed()
    }
}
