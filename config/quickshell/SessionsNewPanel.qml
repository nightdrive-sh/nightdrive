import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.kit as Kit
import "SessionsNewPick.js" as Pick

// What the bottom bar's + (SessionsNew.qml, #3792) opens above it: today's tasks in Tasks (due today and late, as its
// Today), a click starting one as its Do task does (`tasks do N`: the task's page instead when it can't start, say with no
// folder yet), and at the bottom a new session in ~/Projects (Claude.newSession, as the Claude menu's New session).
// A task already in the bar (its run: Claude.sessions' task) opens its page instead, as its chip does: Do task there
// would write "go on" to a run that may be waiting for you. Without the Tasks plugin, only New session.
// A card as the top bar's menus (shell.qml), grown upwards: the whole screen but the bar catches the clicks around it
// (and OutsideClick the other screens'), it has the keyboard (↑/↓, Enter, Esc), and the bar stays clickable, so the +
// closes it again. Not named …Menu.qml: shell.qml takes those for the top bar's menus.
PanelWindow {
    id: p
    required property var bar             // SessionsBar
    readonly property int cardW: 460   // wider than the top bar's menus: tasks' titles are long
    readonly property int edge: 10        // from the screen's sides
    readonly property int lift: 6         // between the card and the bar
    readonly property int pad: 16         // the card's sides
    readonly property int gap: 4          // between its rows
    readonly property int peek: 24        // how much of the next row shows where the list is cut
    readonly property real maxShare: 0.5  // of the screen's height the card may take; more tasks scroll (#5102)
    readonly property string tasksCmd: Quickshell.env("HOME") + "/.local/bin/tasks"

    property real anchorX: 0              // the +'s centre (show)
    property var tasks: []                // `tasks list --view today --json`'s tasks
    property bool hasTasks: false         // the Tasks plugin answered
    property bool loaded: false
    // The row picked by the keyboard, by what it is (SessionsNewPick.js: the poll replaces tasks, #4761); sel is its index
    property var pick: null
    readonly property int sel: Pick.index(pick, tasks)

    onSelChanged: flick.reveal(sel)

    function show(x) { anchorX = x; pick = null; flick.contentY = 0; refresh(); visible = true }
    function close() { visible = false }
    function refresh() { proc.running = true }

    // A task's run in the bar (Claude.qml: a run's session has its task's number), or null
    function runOf(t) { return Claude.sessions.find(s => s.task === t.number) || null }
    function start(t) {
        const s = runOf(t)
        if (s) Claude.focus(s)
        else Quickshell.execDetached([tasksCmd, "do", String(t.number)])
        close()
    }
    function newSession() { Claude.newSession(""); close() }
    function activate(i) { if (i >= 0 && i < tasks.length) start(tasks[i]); else if (i === tasks.length) newSession() }
    // The list is named only when today's tasks come from more than one
    readonly property bool manyLists: tasks.some(t => t.list_id !== (tasks[0] || {}).list_id)
    function detail(t) {
        const s = runOf(t)
        if (s) return s.state === "working" ? "" : "in the bar"
        return [t.overdue ? "late" : "", manyLists ? t.list : ""].filter(x => x).join(" · ")
    }
    function kindIcon(k) { return k === "bug" ? "bug" : k === "feature" ? "blocks" : k === "idea" ? "lightbulb" : "circle" }

    Sh {
        id: proc
        command: [p.tasksCmd, "list", "--view", "today", "--json", "--note-chars", "0"]
        onResult: text => {
            let v = null
            try { v = JSON.parse(text) } catch (e) {}
            p.hasTasks = !!(v && v.tasks)
            const next = p.hasTasks ? v.tasks : []
            if (JSON.stringify(next) !== JSON.stringify(p.tasks)) p.tasks = next   // the poll rebuilds nothing unchanged
            p.loaded = true
        }
    }
    // While open: a task started elsewhere or done shows here too
    Timer { interval: 5000; repeat: true; running: p.visible; onTriggered: p.refresh() }

    // Gone with the bar (a fullscreen drawer, the bar turned off) and with its sessions
    Connections { target: BottomBar; function onSessionsChanged() { if (!BottomBar.sessions) p.close() } }
    Connections { target: p.bar; function onVisibleChanged() { if (!p.bar.visible) p.close() } }

    visible: false
    screen: bar.screen
    anchors { top: true; bottom: true; left: true; right: true }
    margins { bottom: bar.height }        // the bar stays clickable
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "nightdrive-menu"
    // As the top bar's menus: OnDemand gets the keyboard as it maps; Exclusive would take every screen's clicks
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand

    OutsideClick {
        active: p.visible
        exceptScreen: p.screen ? p.screen.name : ""
        onClicked: p.close()
    }

    MouseArea { anchors.fill: parent; onClicked: p.close() }
    Item {
        anchors.fill: parent
        focus: true
        Keys.onEscapePressed: p.close()
        Keys.onPressed: event => {
            MenuPointer.moved(event)
            if (event.key === Qt.Key_Down) { p.pick = Pick.move(p.pick, p.tasks, 1); event.accepted = true }
            else if (event.key === Qt.Key_Up) { p.pick = Pick.move(p.pick, p.tasks, -1); event.accepted = true }
            else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && p.sel >= 0) { p.activate(p.sel); event.accepted = true }
        }
    }

    Rectangle {
        id: card
        width: Math.min(p.cardW, parent.width - 2 * p.edge)
        x: Math.max(p.edge, Math.min(parent.width - width - p.edge, p.anchorX - width / 2))
        readonly property real listY: 10 + (head.visible ? head.height + p.gap : 0)
        readonly property real footRoom: foot.height + 16 + (list.implicitHeight > 0 ? p.gap : 0)
        readonly property real listMost: Math.min(p.maxShare * (p.screen ? p.screen.height : parent.height),
                                                  parent.height - 2 * p.edge) - listY - footRoom
        // A list that doesn't fit ends in the middle of a row, never between two, so it is seen to go on
        readonly property real pitch: 34 + p.gap   // MenuRow's height
        height: listY + footRoom + (list.implicitHeight <= listMost ? list.implicitHeight
                                    : Math.max(0, Math.floor((listMost - p.peek) / pitch)) * pitch + p.peek)
        anchors { bottom: parent.bottom; bottomMargin: p.lift }
        radius: 10
        color: Theme.bg

        MouseArea { anchors.fill: parent }   // a click inside doesn't close it
        Kit.AppPointer { c: MenuPointer }

        MenuHeader {
            id: head
            anchors { top: parent.top; left: parent.left; right: parent.right; topMargin: 10; leftMargin: p.pad; rightMargin: p.pad }
            visible: p.hasTasks
            title: "Today"
            action: "Open Tasks"
            onActionClicked: { Quickshell.execDetached([p.tasksCmd]); p.close() }
        }

        // Only the tasks scroll: the header and New session stay in sight however many there are (#5102)
        Flickable {
            id: flick
            // 8 px wider on each side than the rest: the rows' highlight reaches that far (MenuRow's reach), and the clip would cut it
            anchors { left: parent.left; right: parent.right; leftMargin: p.pad - 8; rightMargin: p.pad - 8 }
            y: card.listY
            height: Math.max(0, card.height - card.listY - card.footRoom)
            contentHeight: list.implicitHeight
            interactive: contentHeight > height + 0.5
            clip: interactive
            boundsBehavior: Flickable.StopAtBounds
            TouchScroll { view: flick; enabled: flick.interactive }

            // The row the arrows picked, scrolled into sight, clear of the fade under it
            function reveal(i) {
                const it = rows.itemAt(i)
                if (!it) return
                if (it.y < contentY) contentY = it.y
                else contentY = Math.max(contentY, Math.min(contentHeight, it.y + card.pitch + p.peek) - height)
            }

            Column {
                id: list
                x: 8
                width: flick.width - 16
                spacing: p.gap
                Repeater {
                    id: rows
                    model: p.tasks
                    delegate: MenuRow {
                        required property var modelData
                        required property int index
                        readonly property var run: p.runOf(modelData)
                        width: list.width
                        icon: run && run.state === "working" ? "loader" : p.kindIcon(modelData.kind)
                        iconColor: run ? Theme.accent : modelData.overdue ? Theme.warning : "transparent"
                        tag: "#" + modelData.number
                        label: modelData.title
                        detail: p.detail(modelData)
                        busy: !!run && run.state === "working"
                        navSelected: p.sel === index
                        onClicked: p.start(modelData)
                    }
                }
            }
        }

        // More below: the last row fades out, so a cut list reads as one that goes on (as AskClaudeThread)
        Rectangle {
            anchors { left: flick.left; right: flick.right; bottom: flick.bottom }
            height: p.peek
            visible: opacity > 0
            opacity: flick.interactive && flick.contentY + flick.height < flick.contentHeight - 1 ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 140; easing.type: Easing.OutQuad } }
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.rgba(card.color.r, card.color.g, card.color.b, 0) }
                GradientStop { position: 1; color: card.color }
            }
        }

        Column {
            id: foot
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right; bottomMargin: 16; leftMargin: p.pad; rightMargin: p.pad }
            spacing: p.gap
            MenuNote {
                text: p.hasTasks && p.loaded && p.tasks.length === 0 ? "Nothing due today" : ""
            }
            MenuButton {
                gap: p.hasTasks ? 6 : 0
                icon: "terminal"
                label: "New session"
                navSelected: p.sel === p.tasks.length
                onClicked: p.newSession()
            }
        }
    }
}
