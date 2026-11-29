import QtQuick
import qs
import "Status.js" as Status

// A view of the sidebar: its name big, a line under it (how many, and a project's folder), New task at the right,
// then the tasks as thick rows (TaskLine). ↑ ↓ or j k move, ⏎ opens (shell.qml's keys).
Item {
    id: page
    required property var c
    property var view: ({})
    property var tasks: []            // the view's (Status.shown)
    property var every: []            // all of them, for the counts of tasks inside a task
    property var states: ({})
    property string folder: ""
    property int current: 0
    signal opened(var task)
    signal newTask()
    signal setFolder()

    Text {
        id: heading
        x: page.c.pad + 16; y: 34
        text: page.view.name || ""
        font.family: page.c.font
        font.pixelSize: page.c.titleSize
        font.weight: Font.DemiBold
        font.letterSpacing: -0.4
        color: page.c.title
    }
    Text {
        id: sub
        anchors.left: heading.left
        anchors.top: heading.bottom; anchors.topMargin: 6
        text: {
            const n = page.tasks.length
            const count = n === 0 ? "" : n + (n === 1 ? " task" : " tasks")
            if (page.view.kind !== "list") return count
            return [count, page.folder ? page.folder.replace(/^\/home\/[^/]+/, "~") : "No folder for Claude yet"]
                   .filter(x => x).join("   ·   ")
        }
        font.family: page.c.font; font.pixelSize: 13
        color: page.c.dim
        TapHandler { enabled: page.view.kind === "list"; onTapped: page.setFolder() }
        HoverHandler { enabled: page.view.kind === "list"; cursorShape: Qt.PointingHandCursor }
    }
    Button {
        c: page.c
        anchors.right: parent.right; anchors.rightMargin: page.c.pad + 16
        anchors.verticalCenter: heading.verticalCenter
        glyph: "plus"
        text: "New task"
        visible: page.view.kind === "list"
        onClicked: page.newTask()
    }

    ListView {
        id: list
        anchors.top: sub.bottom; anchors.topMargin: 22
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.leftMargin: page.c.pad - 16; anchors.rightMargin: page.c.pad - 16
        clip: true
        model: page.tasks
        currentIndex: page.current
        boundsBehavior: Flickable.StopAtBounds
        bottomMargin: 24
        delegate: TaskLine {
            required property var modelData
            required property int index
            width: list.width
            c: page.c
            task: modelData
            st: page.states[modelData.id] || { kind: "", last: "" }
            inner: Status.children(modelData, page.every)
            selected: index === page.current
            showList: page.view.kind !== "list"
            onOpened: page.opened(modelData)
        }
    }

    Text {
        anchors.centerIn: list
        visible: page.tasks.length === 0
        width: Math.min(420, list.width - 40)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        lineHeight: 1.3
        text: page.view.kind === "needs" ? "Nothing waits for you. Claude's questions and finished work come here."
            : page.view.kind === "today" ? "Nothing due today."
            : page.view.kind === "done" ? "Nothing done yet."
            : "No tasks here yet. New task (n) adds one."
        font.family: page.c.font; font.pixelSize: 14
        color: page.c.faint
    }
}
