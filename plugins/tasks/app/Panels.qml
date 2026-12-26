import QtQuick
import qs.kit

// The main window's panels and questions, each made when first opened (#6050): at the window's start they only held up its
// first frame. Out of shell.qml, which has the menus: those are light. What is made comes over what is in the window's
// key root (under) without a z; what must stay over it has one there, in the order they had when all were made at the
// start: the key sheet, the questions, an action's result (1), the toast (its own, over them all).
Item {
    id: root
    required property var app           // shell.qml's window
    required property Item under
    required property var edits         // TaskEdits
    required property var undos
    required property var cli
    required property var actionCli
    required property var actions
    required property var askMenu
    required property var toast
    readonly property real over: 0.2    // the questions' z

    function up(later) { return later.item !== null && later.item.visible }
    // One that takes the window's keys whole, and any of them
    readonly property bool overlaid: up(ask) || up(doneAsk) || newTask.shown || up(duePanel) || popup.shown || up(look)
        || (actionsMenu.item !== null && actionsMenu.item.shown)
    readonly property bool any: overlaid || up(settings) || up(askEdit) || up(askRowEdit)

    function due(t) { duePanel.made().open(t) }
    function openSettings() { settings.made().open() }
    function editAsk(row) { askEdit.made().open(row) }
    // What the window's parts are given in place of the panels: the same calls, which make them
    readonly property var askText: ({ open: (...a) => ask.made().open(...a) })             // a title or a folder asked for
    readonly property var confirm: ({ ask: (...a) => doneAsk.made().ask(...a) })
    readonly property var projectLook: ({ open: l => look.made().open(l) })
    readonly property var action: ({ open: anchor => actionsMenu.made().open(anchor), ended: e => actionsMenu.made().ended(e),
                                     show: id => actionsMenu.made().show(id) })
    readonly property alias askNew: newTask
    readonly property var parts: ({ settings: settings, actions: actionsMenu })      // for the tests
    readonly property alias duePopup: popup

    // The keys come back to the window once one closes
    function backFrom(panel) { panel.visibleChanged.connect(() => { if (!panel.visible) root.app.keysBack() }) }

    AppLater {
        id: duePanel
        under: root.under
        file: Qt.resolvedUrl("DuePanel.qml")
        given: () => ({ c: root.app.look, app: root.app, edits: root.edits })
        onCame: item => root.backFrom(item)
    }
    // The due from its own place on a task's page (#3881), and DueMenu's Pick a day…
    QtObject {
        id: popup
        readonly property bool shown: later.item !== null && later.item.shown
        function open(...a) { later.made().open(...a) }
        readonly property AppLater later: AppLater {
            under: root.under
            file: Qt.resolvedUrl("DuePopup.qml")
            given: () => ({ c: root.app.look, edits: root.edits })
            onCame: item => item.closed.connect(root.app.keysBack)
        }
    }
    AppLater {
        id: settings
        under: root.under
        file: Qt.resolvedUrl("SettingsPanel.qml")
        given: () => ({ c: root.app.look })
        onCame: item => { item.closed.connect(root.app.keysBack); item.editAsk.connect(() => root.app.editAsk()) }
    }
    AppLater {
        id: askEdit
        under: root.under
        file: Qt.resolvedUrl("AskEdit.qml")
        given: () => ({ c: root.app.look, cli: root.cli, toast: root.toast, askMenu: root.askMenu,
                        editor: { open: (q, done) => askRowEdit.made().open(q, done) } })
        onCame: item => item.closed.connect(root.app.keysBack)
    }
    // Over the Ask menu's rows, which get the keys back once it closes
    AppLater {
        id: askRowEdit
        under: root.under
        file: Qt.resolvedUrl("AskRowEdit.qml")
        given: () => ({ c: root.app.look })
        onCame: item => item.closed.connect(() => askEdit.item.forceActiveFocus())
    }
    AppLater {
        id: look
        under: root.under
        file: Qt.resolvedUrl("ProjectLook.qml")
        given: () => ({ c: root.app.look, app: root.app, cli: root.cli, toast: root.toast, undos: root.undos })
    }
    AppLater {
        id: actionsMenu
        under: root.under
        file: Qt.resolvedUrl("ActionsMenu.qml")
        given: () => ({ c: root.app.look, app: root.app, cli: root.actionCli, toast: root.toast, actions: root.actions })
        onCame: item => item.closed.connect(root.app.keysBack)
    }
    AppLater {
        id: ask
        under: root.under
        file: Qt.resolvedUrl("AskText.qml")
        given: () => ({ c: root.app.look, z: root.over })
        onCame: item => item.closed.connect(root.app.keysBack)
    }
    AppLater {
        id: doneAsk
        under: root.under
        file: Qt.resolvedUrl("DoneAsk.qml")
        given: () => ({ c: root.app.look, z: root.over })
        onCame: item => root.backFrom(item)
    }
    // New task's own (TaskEdits.add): its title and due (#3911), ⏎ adds, ⇧⏎ adds and does it (#3922), ⌃⇧⏎ opens it (#4100)
    NewTaskLater {
        id: newTask
        parent: root.under
        z: root.over
        c: root.app.look
        edits: root.edits; toast: root.toast; today: root.app.today
        onClosed: root.app.keysBack()
    }
}
