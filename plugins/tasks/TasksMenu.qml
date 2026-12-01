import QtQuick
import Quickshell
import qs

// Tasks' menu, from the top bar's checklist (#4057): today's tasks (a click opens one in Tasks), and at the bottom Add
// task, which opens the launcher's Tasks with its field ready (TasksLevels.qml, as Hyper Space does), and Open Tasks. The
// list is `tasks list --view today --json` as it is: nothing is worked out here.
Column {
    id: m
    width: parent ? parent.width : 360
    spacing: 8
    signal close()
    readonly property int preferredWidth: 360   // room for a title beside its project

    readonly property int shown: 6              // today's tasks listed; the rest are in the window
    // The plugin's command by its path: ~/.local/bin may not be in Quickshell's PATH
    readonly property string app: Qt.resolvedUrl("bin/tasks").toString().replace(/^file:\/\//, "")
    property var today: []
    property int count: 0
    property bool loaded: false
    property bool failed: false

    function run(args) { Quickshell.execDetached([m.app].concat(args)); m.close() }

    Component.onCompleted: todayProc.running = true
    Sh {
        id: todayProc
        command: [m.app, "list", "--view", "today", "--json"]
        onResult: text => {
            try {
                const j = JSON.parse(text)
                const open = (j.tasks || []).filter(t => !t.done)
                m.today = open.slice(0, m.shown); m.count = open.length; m.failed = false
            } catch (e) { m.failed = true }
            m.loaded = true
        }
    }

    MenuHeader {
        width: parent.width
        title: "Tasks"
        subtitle: m.count ? m.count + " today" : ""
    }

    MenuNote {
        visible: text !== ""        // an empty one still takes the column's spacing
        variant: m.failed ? "danger" : "dim"
        text: !m.loaded || m.today.length ? "" : m.failed ? "Couldn't read the tasks (tasks list)." : "Nothing due today."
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
        icon: "plus"
        label: "Add task"
        onClicked: { Quickshell.execDetached(["qs", "ipc", "call", "launcher", "openLevel", "tasks"]); m.close() }
    }
    MenuButton {
        icon: "list-checks"
        label: "Open Tasks"
        onClicked: m.run([])
    }
}
