import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Today (#3287): the day's review in one window, gathered from the apps that have it (Store: `today show --json`):
// the calendar, tasks due, what needs you in Tasks, Claude's suggestions on a quiet day, unread mail, Inbox and the
// Claude sessions waiting. The views in the sidebar (Sidebar), the review in a list (ReviewList, ItemRow). This file
// holds the window together: the narrow window's turns, the IPC (`today settings`), the keys (their sheet:
// KeyHelp.qml), Ask Claude.
ShellRoot {
    id: shell
    // Where the window is, over a restart, a crash and a reload on save (#5906)
    TodayKeep { id: todayKeep; store: store; list: list }
    // kit/app.sh's restart: not the user's own close, so all of the place comes back
    IpcHandler { target: "leave"; function quit(): void { todayKeep.leave(); Qt.quit() } }
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Today"
        implicitWidth: 1100
        implicitHeight: 780
        color: c.bg
        onClosed: { todayKeep.close(); Qt.quit() }       // the user's own close: the next start has the view alone

        AppLook { id: c; compact: win.width < 900 }
        Store { id: store; onChanged: said => toast.show(said) }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        // Opened again (a click on the invitation, the launcher): the day may have moved on
        onVisibleChanged: if (visible) store.reload()

        // In the grid of cards; from the left ones, and in a list, h l ← → are the shared keys
        function cardLeft() { if (!list.gridShown || !list.sideways(-1)) return keys.pass }
        function cardRight() { if (!list.gridShown) return keys.pass; list.sideways(1) }
        function markDone() { store.done(store.index) || toast.show("Ctrl D marks a task done") }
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
        // Turned off, there is no part to go to, and asking would only empty what was suggested before (#5687)
        function suggestAgain() {
            if (!store.data) return
            if (!store.suggestOn) return toast.show("Claude's suggestions are off: Settings turns them on")
            store.suggest(true)
            if (store.view !== "all" && store.view !== "suggest") store.view = "suggest"
        }

        IpcHandler {
            target: "today"
            function openSettings(): void { win.showSettings() }
            function reload(): void { store.reload() }
            // `today` with a part: that view (all, events, tasks, needs, suggest, mail, inbox, sessions)
            function openView(key: string): void { store.view = key || "all"; keys.toList() }
        }
        Shortcut { sequence: "F5"; onActivated: store.reload() }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            // Overview's cards are a grid (ReviewList, #4458): hjkl and the arrows move in it, only ⏎ and o open; one part's
            // view is a list, where they are the shared keys
            AppKeys {
                id: keys
                app: "today"
                c: win.look
                sheet: sheet; sidebar: nav; list: list; view: null
                navCount: nav.views.length; navIndex: nav.current
                onNavPicked: i => nav.openAt(i)
                index: store.index
                enter: () => {}
                does: ({
                    move: d => list.gridShown ? list.vertical(d) : store.step(d),
                    ends: last => store.ends(last),
                    open: () => store.open(store.index),
                    close: () => { if (store.view === "all") return keys.pass; store.view = "all" },
                    reload: () => store.reload(),
                    settings: () => win.showSettings()
                })
                own: ({
                    h: () => win.cardLeft(), "←": () => win.cardLeft(), l: () => win.cardRight(), "→": () => win.cardRight(),
                    "Ctrl D": () => win.markDone(),
                    t: () => { if (!store.forToday(store.index)) toast.show("t puts a task on today") },
                    w: () => win.moveOff(),
                    r: () => win.suggestAgain(),
                    "⇧C": () => win.askClaude()
                })
                navOwn: ({ "Ctrl D": () => win.markDone() })
            }

            Sidebar {
                id: nav
                visible: keys.navShown
                Layout.preferredWidth: keys.onePane ? -1 : win.width < 900 ? 200 : 236
                Layout.fillWidth: keys.onePane
                Layout.fillHeight: true
                z: 1
                c: win.look
                store: store
                active: activeFocus
                onChosen: if (keys.onePane) keys.toList()
            }
            ReviewList {
                id: list
                visible: keys.listShown
                Layout.fillWidth: true
                Layout.fillHeight: true
                c: win.look
                store: store
                navShown: keys.navShown
                active: activeFocus
                focus: true
                onShowNav: keys.toSidebar()
                onAskClaude: win.askClaude()
                onSettings: win.showSettings()
            }
        }

        SettingsPanel {
            id: settings
            visible: false
            behind: content
            c: win.look
            store: store
            onSaid: text => toast.show(text)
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
