import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// Inbox, Nightdrive's window for the messages Claude's sessions and apps leave to look at later (#3132; kept and acted
// on by the core's `nightdrive inbox`, config/inbox): Inbox, Unread and Archive (NavSidebar), the messages
// newest first (MessageList), and the open one with its text, buttons and pictures (MessageView). A run button asks
// first (RunPanel), a land one too (TaskButtons), a picture opens over the window (ImageViewer). This file holds the window together: the narrow
// window's turns, the IPC, what the keys do (kit/AppKeys; their sheet: KeyHelp.qml) and what the bar's and the message's buttons do.
ShellRoot {
    FloatingWindow {
        id: win
        AppTestKeys {}   // `nightdrive testwin keys` reach it without the user's focus (#4266)
        title: "Inbox"
        implicitWidth: 1100
        implicitHeight: 700
        color: c.bg
        onClosed: Qt.quit()

        AppLook { id: c; compact: win.width < 900 }     // a small window: less room at the edges, as Tasks' (#3977)
        AppOption { id: option }
        Store { id: store }
        Actions { id: actions; command: store.command }
        KeyHelp { id: keyHelp }
        readonly property QtObject look: c

        // Narrow windows, as Notes': below navMin the sidebar hides (Tab or the list's button shows it), and below
        // onePaneMax the list and the message take turns: Esc on the message shows the list, a click or Enter on a
        // message the message; there Tab shows the sidebar in the list's place. ⌘B shows and hides the sidebars.
        readonly property int navMin: 960
        readonly property int onePaneMax: 720
        // Mail's measures, so the two windows line up: the sidebar's title and the list's search are headerHeight
        // high, the first row headerGap under them, and the bar over the message barHeight high
        readonly property int headerHeight: 22
        readonly property int headerGap: 30
        readonly property int barHeight: 54
        // Mail's lines (#3977): the logo's top (Tasks' place), the search's and the bar's top level with it, the first rows' top
        FontMetrics { id: name17; font.family: c.mono; font.pixelSize: 17; font.weight: Font.Bold }
        readonly property int logoTop: c.top - (c.compact ? 0 : 2) - 2
        readonly property int barTop: c.top - (c.compact ? 0 : 2) - 7
        readonly property real rowsTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)
        readonly property bool onePane: width < onePaneMax
        property var sidebarChoice: null
        property var navChoice: null
        property bool listOpen: true                // in one pane: the list shows instead of the message
        property bool navOpen: false                // in one pane, with the list open: the sidebar instead of it
        readonly property bool sidebarShown: onePane ? listOpen && !navOpen : sidebarChoice !== null ? sidebarChoice : true
        readonly property bool navShown: onePane ? listOpen && navOpen
            : sidebarShown && (navChoice !== null ? navChoice : width >= navMin)
        onOnePaneChanged: { listOpen = true; navOpen = false }
        function toggleSidebar() { if (onePane) { listOpen = !listOpen; navOpen = false } else sidebarChoice = !sidebarShown }
        readonly property bool narrowList: onePane && listOpen && !navOpen
        readonly property bool narrowMessage: onePane && !listOpen
        property bool navForKeys: false
        function toFolders() {
            if (nav.activeFocus) return fromFolders()
            navForKeys = !navShown
            if (onePane) { listOpen = true; navOpen = true }
            else if (navForKeys) { sidebarChoice = true; navChoice = true }
            nav.forceActiveFocus()
        }
        function fromFolders() {
            if (onePane) navOpen = false
            else if (navForKeys) navChoice = null
            navForKeys = false
            view.forceActiveFocus()
        }
        function pick(id) { sel.clear(); store.picked = id; listOpen = false; navOpen = false; view.forceActiveFocus() }
        function find() {
            if (onePane) { listOpen = true; navOpen = false } else sidebarChoice = true
            list.field.forceActiveFocus()
        }
        function searchDone(clear) {
            if (clear) { list.field.text = ""; store.setSearch("") }
            view.forceActiveFocus()
        }

        function failed(text) { toast.show(text, { danger: true }) }
        // Archive, read and delete, on the open message or every selected one (MessageOps.qml)
        MessageOps { id: ops; store: store; actions: actions; toast: toast }
        readonly property QtObject sel: store.selection
        function archive() { ops.archive() }
        function toggleRead() { ops.toggleRead() }
        // Delete asks first, about what was selected when it was pressed
        property var deleting: []
        function askDelete() { deleting = sel.targets(); if (deleting.length) confirm.visible = true }
        function remove() { if (deleting.length) ops.remove(deleting); deleting = [] }
        // The open message's session, task or Make a task
        function press(which) { if (store.message) pressOn(store.message.id, which, false) }
        // A button of the message it was seen on (seen: the button); a run one only by way of its card (ask)
        function pressOn(id, which, yes, seen) {
            actions.press(id, which, yes, r => toast.show(
                r.kind === "make" ? "New task in Tasks: pick its project"
                : r.copied ? "Copied " + r.copied + ": no task address set (docs/inbox.md)"
                : r.ran ? "Started " + r.label : r.session ? "Going to the session" : "Opened " + r.label), failed, "", seen)
        }
        function ask(i) {
            const m = store.message
            const a = m && m.actions ? m.actions[i] : null
            if (!a) return
            if (a.kind === "try" || a.kind === "land") return taskButtons.press(i)
            if (a.kind !== "run") return pressOn(m.id, String(i), false, a)
            runPanel.ask(m.id, i, a, m.sender.label, m.sender.kind === "other")
        }
        function firstImage() {
            const imgs = store.message ? (store.message.attachments || []).filter(f => (f.type || "").startsWith("image/")) : []
            if (imgs.length) viewer.show(imgs, 0)
        }

        IpcHandler {
            target: "inbox"
            function refresh(): void { store.raw = ""; store.refresh() }
            // `inbox show ID`: picked, from the inbox or the archive it is in
            function pick(id: string): void { store.follow(id, false); win.listOpen = false }
            function pickArchived(id: string): void { store.follow(id, true); win.listOpen = false }
            // `press N`: the open message's button N (0 the first), as a click: a run or land one asks on its card first
            function press(n: int): void { win.ask(n) }
        }

        RowLayout {
            id: content
            anchors.fill: parent
            spacing: 0
            AppPointer { c: win.look }
            // The message has the keys, not the list beside it. The window's three panes and the selection are its own
            // (above, Selection.qml): AppKeys has two panes and marks without a ⇧ range's anchor
            AppKeys {
                id: keys
                app: "inbox"
                c: win.look
                sheet: sheet; sidebar: nav; list: view; view: list.view; option: option
                onePaneMax: 0
                marks: false
                navCount: nav.views.length; navIndex: nav.current
                onNavPicked: i => nav.openAt(i)
                rows: store.messages; index: store.index
                onPicked: i => { win.sel.clear(); store.pickAt(i) }
                does: ({
                    // After s the keys move and keep what is selected; otherwise moving on leaves it, as Mail's arrows do
                    move: d => win.sel.marking ? win.sel.moveMarking(d) : keys.pass,
                    // Narrow: the message in the list's place (Mail's and Files' open), and back to the list
                    open: () => { if (!win.narrowList) return keys.pass; if (store.message) win.listOpen = false },
                    back: () => { if (win.narrowMessage) win.listOpen = true; else win.toFolders() },
                    panes: () => win.toFolders(),
                    views: i => nav.openAt(i),
                    search: () => win.find(),
                    close: () => win.letGo(),
                    select: t => {
                        if (t === "⌘a") win.sel.all()
                        else if (t !== "s") win.sel.range(store.index + (t === "⇧↑" ? -1 : 1))
                        else if (!win.narrowMessage) win.sel.markNext()
                    },
                    "delete": () => win.askDelete(),
                    undo: () => toast.act(),
                    sidebar: () => win.toggleSidebar()
                })
                navDoes: ({
                    open: () => win.fromFolders(), back: () => win.fromFolders(), panes: () => win.fromFolders(), close: () => win.fromFolders(),
                    views: i => nav.openAt(i),
                    sidebar: () => win.toggleSidebar()
                })
                ownRepeats: ["⇧J", "⇧K", "s"]
                own: ({
                    "⇧J": () => win.sel.range(store.index + 1), "⇧K": () => win.sel.range(store.index - 1),
                    a: () => win.archive(),
                    u: () => win.toggleRead(), "⇧U": () => ops.allRead(),
                    "⌫": () => win.askDelete(),
                    // The message's buttons, on ⌥ since 1–3 are the views as in Mail (#3672)
                    "⌥1": () => win.ask(0), "⌥2": () => win.ask(1), "⌥3": () => win.ask(2), "⌥4": () => win.ask(3),
                    "⌥5": () => win.ask(4), "⌥6": () => win.ask(5), "⌥7": () => win.ask(6), "⌥8": () => win.ask(7),
                    "⇧S": () => { if (store.message && store.message.from.kind === "claude") win.press("session") },
                    t: () => { if (store.message && store.message.task) win.press("task") },
                    // Make a task from it (#3955), or once made, open that task
                    "⇧T": () => { if (store.message) win.press(store.message.made ? "made" : "make") },
                    i: () => win.firstImage(),
                    // The message's sounds: p plays or pauses, ← → the one before or after (to compare a few quickly)
                    p: () => { if (!view.sounds.any) return keys.pass; view.sounds.toggle() },
                    "←": () => { if (!view.sounds.any) return keys.pass; view.sounds.step(-1) },
                    "→": () => { if (win.narrowList || !view.sounds.any) return keys.pass; view.sounds.step(1) },
                    Space: () => view.scroll(view.height - 120), "⇧Space": () => view.scroll(120 - view.height),
                    PgDn: () => view.scroll(view.height - 120), PgUp: () => view.scroll(120 - view.height)
                })
            }

            NavSidebar {
                id: nav
                visible: win.navShown
                Layout.preferredWidth: win.onePane ? -1 : win.width < 900 ? 168 : 208
                Layout.fillWidth: win.onePane
                z: 1
                c: win.look
                store: store
                headerHeight: 2 * 18 + win.headerHeight
                titleSize: 19                       // the logo as Tasks' and Mail's (#3977)
                titleY: win.logoTop
                contentTop: win.rowsTop
                active: activeFocus
                onChosen: if (win.onePane) win.navOpen = false
            }
            MessageList {
                id: list
                visible: win.sidebarShown
                navShown: win.navShown
                onShowNav: win.toFolders()
                Layout.preferredWidth: win.onePane ? -1 : Math.max(280, Math.min(460, win.width * 0.32 - 20))   // as Mail's (#4237)
                barHeight: win.barHeight
                searchHeight: 36
                searchTop: win.barTop
                firstRow: win.rowsTop
                Layout.fillWidth: win.onePane
                c: win.look
                store: store
                onSearchDone: clear => win.searchDone(clear)
                active: view.activeFocus
                onPicked: id => win.pick(id)
                onPickedRange: i => { win.sel.range(i); view.forceActiveFocus() }
                onPickedOne: i => { win.sel.toggle(i); view.forceActiveFocus() }
            }
            // While the list shows in one pane the message is there at no width: it keeps the keyboard, so the arrows
            // still move between the messages, as in Notes
            MessageView {
                id: view
                Layout.preferredWidth: win.onePane && win.listOpen ? 0 : -1
                Layout.fillWidth: !(win.onePane && win.listOpen)
                Layout.fillHeight: true
                clip: true
                c: win.look
                store: store
                onePane: win.onePane
                barHeight: win.barHeight
                barTop: win.barTop
                firstRow: win.rowsTop
                focus: true
                onBack: win.listOpen = true
                onArchive: win.archive()
                onToggleRead: win.toggleRead()
                onRemove: win.askDelete()
                onPress: which => win.press(which)
                onAsk: i => win.ask(i)
                onViewImage: (images, i) => viewer.show(images, i)
                onNotice: (text, danger) => toast.show(text, { danger: danger })
            }
        }

        // Esc, a step at a time: the selection, the narrow window's message, the search
        function letGo() {
            if (sel.any) sel.clear()
            else if (narrowMessage) listOpen = true
            else if (store.search) searchDone(true)
            else return keys.pass
        }

        AppConfirm {
            id: confirm
            visible: false
            behind: content
            c: win.look
            cardWidth: Math.min(440, win.width - 32)
            question: win.deleting.length > 1 ? "Delete " + win.deleting.length + " messages?"
                : win.deleting.length ? "Delete “" + win.deleting[0].title + "”?" : ""
            detail: win.deleting.length > 1 ? "They go for good, with their files. Archive (a) keeps them out of the way instead."
                : "It goes for good, with its files. Archive (a) keeps it out of the way instead."
            onAnswered: ok => { visible = false; if (ok) win.remove(); else win.deleting = []; view.forceActiveFocus() }
        }
        RunPanel {
            id: runPanel
            visible: false
            behind: content
            c: win.look
            cardWidth: Math.min(560, win.width - 32)
            onAnswered: ok => { visible = false; if (ok) win.pressOn(messageId, String(index), true, action); view.forceActiveFocus() }
        }
        // A run's Try and Land (#3971): Land's card, Try's menu of several
        TaskButtons {
            id: taskButtons
            c: win.look; store: store; actions: actions; toast: toast
            behind: content
            anchor: view.buttons
            onDone: view.forceActiveFocus()
        }
        ImageViewer { id: viewer; c: win.look; behind: content; onClosed: view.forceActiveFocus() }
        KeySheet { id: sheet; c: win.look; groups: keyHelp.groups }
        AppToast { id: toast; c: win.look }
    }

    // A change to the app's QML reloads it once the files have settled, not on each write of a checkout (#3821)
    AppReload {}
}
