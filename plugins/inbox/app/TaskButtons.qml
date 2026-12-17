import QtQuick
import Quickshell
import qs.kit

// A finished run's Try and Land buttons (#3971), which do what its task's page does, by way of `nightdrive inbox press`
// (config/inbox/task_buttons.py, on Tasks' own `tasks try` and `tasks land`). Try opens the one thing there is to try,
// or asks which of several in a menu at the buttons. Land asks first on a card with the commits as they are at that
// moment and where they go, and lands only on its yes; a branch landed already only says so. Laid over the window.
Item {
    id: root
    required property QtObject c
    required property QtObject store
    required property QtObject actions        // Actions.qml
    required property QtObject toast          // kit/AppToast
    property Item behind: null                // the window's content, off while the card shows
    property Item anchor: null                // where the Try menu opens: the message's buttons
    signal done()                             // a card or menu closed: the message takes the keyboard back
    anchors.fill: parent
    readonly property bool asking: card.visible

    function failed(text) { toast.show(text, { danger: true }) }

    // index: the button's place among the open message's
    function press(index) {
        const m = store.message
        const a = m && m.actions ? m.actions[index] : null
        if (!a) return
        if (a.kind === "land") land(m.id, index, a)
        else tryIt(m.id, index, a)
    }

    // The card and the menu keep the message and the button they were opened on: another may be open by their answer.
    // target: the pick from the menu
    function tryIt(id, index, a, target) {
        actions.press(id, String(index), false, r => {
            if (r.choose) {
                menu.messageId = id; menu.index = index; menu.button = a
                menu.open(root.anchor, r.choose.map(t => ({ text: t.label + (t.ready ? "" : " (not ready)"), act: t.id,
                                                            glyph: t.kind === "app" ? "app-window" : t.kind === "terminal"
                                                                   ? "square-terminal" : "monitor" })))
            } else toast.show((r.open ? "Brought forward: " : "Opened ") + r.tried + " from #" + r.task + "'s worktree")
        }, failed, target, a)
    }

    function land(id, index, a) {
        if (a.state && a.state.state === "landed") return toast.show("#" + a.task + " has landed in " + a.state.base + " already")
        // Asked as it is now, not as the message was read: the run may have committed since
        actions.press(id, String(index), false, r => {
            if (r.already) { toast.show("#" + r.task + " has landed in " + r.base + " already"); store.load(); return }
            card.messageId = id; card.index = index; card.button = a
            card.question = "Land #" + r.task + " in " + r.base + "?"
            card.detail = (r.commits.length === 1 ? "Its commit goes" : "Its " + r.commits.length + " commits go")
                + " into " + r.base + " in " + r.checkout.replace(Quickshell.env("HOME"), "~") + ", rebased onto it. Nothing is pushed; `tasks unland "
                + r.task + "` takes it back.\n\n" + r.commits.join("\n")
            card.visible = true
        }, failed, "", a)
    }

    function landNow() {
        const id = card.messageId, index = card.index
        toast.show("Landing…")
        actions.press(id, String(index), true, r => {
            toast.show(r.landed ? "Landed #" + r.task + " in " + r.base + ": " + r.commits.length
                                  + (r.commits.length === 1 ? " commit" : " commits")
                       : r.already ? "#" + r.task + " has landed in " + r.base + " already" : r.reason || "Nothing landed")
            store.load()            // its button shows it landed
        }, failed, "", card.button)
    }

    AppConfirm {
        id: card
        property string messageId: ""
        property int index: -1
        property var button: null
        visible: false
        behind: root.behind
        c: root.c
        cardWidth: Math.min(560, root.width - 32)
        action: "Land"
        glyph: "git-merge"
        onAnswered: ok => { visible = false; if (ok) root.landNow(); root.done() }
    }
    AppMenu {
        id: menu
        property string messageId: ""
        property int index: -1
        property var button: null
        c: root.c
        title: "Try"
        onPicked: item => {
            root.tryIt(messageId, index, button, item.act)
            root.done()
        }
        onClosed: root.done()
    }
}
