import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Today (#3287): the day's review in one window, gathered from the apps that have it (Store: `today show --json`):
// the calendar, tasks due, what needs you in Tasks, Claude's suggestions on a light day, unread mail, Inbox and the
// Claude sessions waiting. The views in the sidebar (Sidebar), the review in a list (ReviewList, ItemRow). This file
// holds the window together: the narrow window's turns, the IPC (`today settings`), the keys (their sheet:
// KeyHelp.qml), Ask Claude.
ShellRoot {
    id: shell
    AppKeep {
        name: "today"
        state: ({ view: store.view })
        onLoaded: kept => { if (kept && kept.view) store.view = kept.view }
    }
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Today"
        implicitWidth: 1100
        implicitHeight: 780
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }
        Store { id: store; onChanged: said => toast.show(said) }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        // Below onePaneMax the sidebar and the list take turns (Tab, h or the header's button show the views, a pick
        // the list again); wider, ⌘B hides the sidebar
        readonly property int onePaneMax: 720
        readonly property bool onePane: width < onePaneMax
        property bool navOpen: false
        property bool sidebarChoice: true
        readonly property bool navShown: onePane ? navOpen : sidebarChoice
        onOnePaneChanged: navOpen = false
        property bool gPending: false
        Timer { id: gTimer; interval: 800; onTriggered: win.gPending = false }
        // Opened again (a click on the invitation, the launcher): the day may have moved on
        onVisibleChanged: if (visible) store.reload()

        function toViews() {
            if (onePane) navOpen = true; else sidebarChoice = true
            nav.forceActiveFocus()
        }
        function fromViews() { navOpen = false; list.forceActiveFocus() }
        function showSettings() { settings.visible = true }
        // ⇧C: Claude's own review in Ask Claude, which reads the day with its tools (as Access lets it) and can act on it
        function askClaude() {
            const text = "Give me a short review of my day: today's calendar, the tasks due or overdue, what needs me in "
                + "Tasks, unread mail and Inbox, and the Claude sessions waiting for me. Then say where I should start. "
                + "Answer in the language my tasks are written in."
            Quickshell.execDetached(["qs", "ipc", "call", "askClaude", "draft", text])
        }
        // w: the picked task off today, as Tasks' w (Jari 5.12.): a few days to pick at its row
        function moveOff() {
            if (!store.isTask(store.index)) return toast.show("w moves a task to another day")
            dueMenu.task = store.act(store.index)
            dueMenu.open(list.rowItem(store.index) || list, [
                { text: "Tomorrow", when: "tomorrow", said: "tomorrow" },
                { text: "Next Monday", when: "mon", said: "next Monday" },
                { text: "In a week", when: "+7d", said: "in a week" },
                { text: "No due", when: "", said: "no due", line: true }])     // Tasks' word, apart (#5139)
        }
        function suggestAgain() {
            store.suggest(true)
            if (store.view !== "all" && store.view !== "suggest") store.view = "suggest"
        }

        IpcHandler {
            target: "today"
            function openSettings(): void { win.showSettings() }
            function reload(): void { store.reload() }
            // `today` with a part: that view (all, events, tasks, needs, suggest, mail, inbox, sessions)
            function openView(key: string): void { store.view = key || "all"; win.fromViews() }
        }
        Shortcut { sequences: ["Ctrl+B", "Meta+B"]; onActivated: win.onePane ? (win.navOpen ? win.fromViews() : win.toViews()) : win.sidebarChoice = !win.sidebarChoice }
        Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }
        Shortcut { sequences: ["Ctrl+R", "Meta+R", "F5"]; onActivated: store.reload() }
        Shortcut { sequences: ["Ctrl+,", "Meta+,"]; enabled: !settings.visible; onActivated: win.showSettings() }
        Shortcut { sequences: ["Ctrl+D"]; enabled: !settings.visible; onActivated: store.done(store.index) || toast.show("Ctrl D marks a task done") }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            Keys.onPressed: e => sheet.pressed(e)        // what the sidebar leaves alone: ?

            Sidebar {
                id: nav
                visible: win.navShown
                Layout.preferredWidth: win.onePane ? -1 : win.width < 900 ? 200 : 236
                Layout.fillWidth: win.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                store: store
                active: activeFocus
                onDone: win.fromViews()
                onChosen: if (win.onePane) win.fromViews()
            }
            ReviewList {
                id: list
                visible: !(win.onePane && win.navOpen)
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                store: store
                navShown: win.navShown
                active: activeFocus
                focus: true
                onShowNav: win.toViews()
                onAskClaude: win.askClaude()
                onSettings: win.showSettings()
                Keys.onPressed: e => win.key(e)
            }
        }

        function key(e) {
            const k = e.key
            const cmd = e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)
            const enter = k === Qt.Key_Return || k === Qt.Key_Enter
            win.look.moved(e)
            sheet.pressed(e)
            if (e.accepted) return
            if (cmd) {
                if (k !== Qt.Key_Down && k !== Qt.Key_Up) return
                nav.step(k === Qt.Key_Down ? 1 : -1)
                e.accepted = true
                return
            }
            const gg = win.gPending && e.text === "g"
            win.gPending = false
            // Overview's cards are a grid (ReviewList, #4458): hjkl and the arrows move in it, only ⏎ and o open;
            // one part's view is a list as before, where l and → open too
            const grid = list.gridShown
            const right = e.text === "l" || k === Qt.Key_Right
            const left = e.text === "h" || k === Qt.Key_Left
            if (k === Qt.Key_Down || k === Qt.Key_J) grid ? list.vertical(1) : store.step(1)
            else if (k === Qt.Key_Up || k === Qt.Key_K) grid ? list.vertical(-1) : store.step(-1)
            else if (k === Qt.Key_Home || gg) store.ends(false)
            else if (e.text === "g") { win.gPending = true; gTimer.restart() }
            else if (k === Qt.Key_End || e.text === "G") store.ends(true)
            else if (enter || e.text === "o" || (right && !grid)) store.open(store.index)
            else if (right) list.sideways(1)
            else if (left && grid && list.sideways(-1)) {}
            else if (left || k === Qt.Key_Tab || k === Qt.Key_Backtab) { win.look.keyboard = true; win.toViews() }
            else if (k >= Qt.Key_1 && k <= Qt.Key_9) nav.openAt(k - Qt.Key_1)
            else if (e.text === "t") { if (!store.forToday(store.index)) toast.show("t puts a task on today") }
            else if (e.text === "w") win.moveOff()
            else if (e.text === "r") win.suggestAgain()
            else if (e.text === "C") win.askClaude()
            else if (k === Qt.Key_Escape) {
                if (store.view !== "all") store.view = "all"
                else return
            }
            else return
            e.accepted = true
        }

        SettingsPanel {
            id: settings
            visible: false
            behind: content
            c: win.look
            store: store
            onDone: { visible = false; list.forceActiveFocus() }
        }
        AppMenu {
            id: dueMenu
            property var task: null     // the task's act (number or UID), not its row: the rows may change while it is open
            c: win.look
            title: "Move it to"
            search: false
            menuWidth: 220
            onPicked: item => store.moveDue(task, item.when, item.said)
            onClosed: list.forceActiveFocus()
        }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    AppReload {}
}
