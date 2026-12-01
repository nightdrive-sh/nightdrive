import QtQuick
import Quickshell
import qs

// Tasks' menu, from the top bar's checklist or Hyper ⇧T anywhere (#4057): a new task without leaving what you are in.
// The field has the keyboard as the menu opens: ⏎ adds the task and leaves the field empty for the next one, ⇧⏎ adds it
// and starts Do task, as the window's New task does; Tab and ⇧Tab pick the project, the chips under it the due (today
// unless changed, as in the window). Under them today's tasks (a click opens one in Tasks) and Open Tasks. The project
// last added to is kept for the next time (STATE_FILE). Everything is `tasks …` as it is: nothing is worked out here.
Column {
    id: m
    width: parent ? parent.width : 360
    spacing: 8
    signal close()
    readonly property int preferredWidth: 380   // room for four or five projects' chips in a row

    readonly property int shown: 5                // today's tasks listed; the rest are in the window
    readonly property var dues: [{ key: "today", label: "Today" }, { key: "tomorrow", label: "Tomorrow" },
                                 { key: "", label: "No due" }]
    // The plugin's command by its path: ~/.local/bin may not be in Quickshell's PATH. bin/tasks, not lib/cli.py: an
    // open window shows the change at once (its `change`)
    readonly property string app: Qt.resolvedUrl("bin/tasks").toString().replace(/^file:\/\//, "")
    readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state")
                                       + "/nightdrive/tasks"
    readonly property string stateFile: stateDir + "/quick-add-list"

    property var projects: []      // tasks lists --json: the pinned first, in their order, then the rest; no archived
    property string listId: ""
    property int due: 0            // index in dues
    property var today: []
    property int todayCount: 0
    property var added: null       // the last task added here, to open it
    property string error: ""
    property bool busy: false

    function run(args) { Quickshell.execDetached([m.app].concat(args)); m.close() }
    function pickNext(step) {
        const n = m.projects.length
        if (!n) return
        const i = m.projects.findIndex(p => p.id === m.listId)
        m.listId = m.projects[((i < 0 ? 0 : i + step) % n + n) % n].id
    }
    function add(andDo) {
        const title = field.text.trim()
        if (!title || m.busy) return
        m.busy = true; m.error = ""
        const d = m.dues[m.due].key
        // "--" before the title: one that starts with "-" is no option
        adder.andDo = andDo
        adder.command = [m.app, "add", "--json"].concat(m.listId ? ["--list", m.listId] : [])
            .concat(d ? ["--due", d] : []).concat(["--", title])
        adder.running = true
    }

    Component.onCompleted: { lists.running = true; todayProc.running = true; Qt.callLater(() => field.forceActiveFocus()) }

    Sh {
        id: lists
        command: ["bash", "-c", 'cat "$1" 2>/dev/null; echo; "$2" lists --json', "sh", m.stateFile, m.app]
        onResult: text => {
            const cut = text.indexOf("\n")
            const last = text.slice(0, cut).trim()
            let all = []
            try { all = JSON.parse(text.slice(cut + 1)) } catch (e) { m.error = "Couldn't read the projects (tasks lists)."; return }
            const open = all.filter(l => !l.archived)
            const pinned = open.filter(l => l.pinned > 0).sort((a, b) => a.pinned - b.pinned)
            m.projects = pinned.concat(open.filter(l => !(l.pinned > 0)))
            if (!m.listId)
                m.listId = (m.projects.find(p => p.id === last) || m.projects[0] || { id: "" }).id
        }
    }
    Sh {
        id: todayProc
        command: [m.app, "list", "--view", "today", "--json"]
        onResult: text => {
            try {
                const j = JSON.parse(text)
                m.today = (j.tasks || []).filter(t => !t.done).slice(0, m.shown)
                m.todayCount = j.count || 0
            } catch (e) { }
        }
    }
    Sh { id: keep }
    Sh {
        id: adder
        property bool andDo: false
        onResult: text => {
            m.busy = false
            let t = null
            try { t = JSON.parse(text) } catch (e) { }
            if (!t || !t.number) { m.error = text.trim() || "Couldn't add the task."; return }
            field.text = ""
            m.added = t
            keep.command = ["bash", "-c", 'mkdir -p "$1" && printf "%s\\n" "$2" > "$1/quick-add-list"', "sh",
                            m.stateDir, t.list_id || m.listId]
            keep.running = true
            if (andDo) m.run(["do", String(t.number)])
            else todayProc.running = true
        }
    }

    MenuHeader {
        width: parent.width
        title: "Tasks"
        subtitle: m.todayCount ? m.todayCount + " today" : ""
    }

    // The field, as Wi-Fi's password field: ⏎ adds, ⇧⏎ adds and does, Tab the project, Esc closes
    Rectangle {
        width: parent.width
        height: 38
        radius: 8
        color: Theme.hover
        border.color: field.activeFocus ? Theme.primary : Theme.border
        TextInput {
            id: field
            anchors { left: parent.left; right: parent.right; leftMargin: 12; rightMargin: 12; verticalCenter: parent.verticalCenter }
            color: Theme.text
            selectionColor: Theme.sel
            clip: true
            font { family: Theme.font; pixelSize: Theme.size.body }
            onAccepted: m.add(false)
            Keys.onPressed: event => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ShiftModifier)) {
                    m.add(true); event.accepted = true
                } else if (event.key === Qt.Key_Tab) { m.pickNext(1); event.accepted = true }
                else if (event.key === Qt.Key_Backtab) { m.pickNext(-1); event.accepted = true }
                else if (event.key === Qt.Key_Escape) { m.close(); event.accepted = true }
            }
            Text {
                visible: field.text === ""
                text: "New task"
                color: Theme.dim
                font: field.font
            }
        }
    }

    Flow {
        width: parent.width
        spacing: 6
        Repeater {
            model: m.projects
            delegate: TasksMenuChip {
                required property var modelData
                icon: modelData.icon || "folder"
                iconColor: modelData.color || Theme.dim
                label: modelData.name
                picked: modelData.id === m.listId
                onClicked: { m.listId = modelData.id; field.forceActiveFocus() }
            }
        }
    }
    Row {
        spacing: 6
        Repeater {
            model: m.dues
            delegate: TasksMenuChip {
                required property var modelData
                required property int index
                icon: modelData.key ? "calendar" : "calendar-off"
                label: modelData.label
                picked: index === m.due
                onClicked: { m.due = index; field.forceActiveFocus() }
            }
        }
    }

    MenuNote {
        visible: text !== ""
        variant: m.error ? "danger" : "dim"
        text: m.error || "⏎ Add · ⇧⏎ Add and do · Tab Project"
    }

    // The one just added: a click opens it in Tasks
    MenuRow {
        visible: m.added !== null
        width: parent.width
        icon: "check"
        label: m.added ? "#" + m.added.number + " " + m.added.title : ""
        detail: m.added ? m.added.list : ""
        onClicked: m.run(["task", String(m.added.number)])
    }

    MenuSection {
        visible: m.today.length > 0
        width: parent.width
        title: "Today"
    }
    Column {
        width: parent.width
        spacing: 2
        visible: m.today.length > 0
        Repeater {
            model: m.today
            delegate: MenuRow {
                required property var modelData
                width: m.width
                icon: modelData.overdue ? "calendar-clock" : "circle"
                label: modelData.title
                detail: modelData.list
                onClicked: m.run(["task", String(modelData.number)])
            }
        }
    }

    MenuButton {
        gap: 10
        icon: "list-checks"
        label: "Open Tasks"
        onClicked: m.run([])
    }
}
