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

    // Every read of the files gives a new array, and a ListView given a new model starts from the top again: in the same
    // view the scroll is kept through it (as the old window's ScrollHold, #3249); another view starts at its top
    readonly property string viewKey: (view.kind || "") + ":" + (view.id || "")
    property string modelKey: ""
    onTasksChanged: {
        const keep = viewKey === modelKey ? list.contentY : null
        modelKey = viewKey
        list.model = tasks
        if (keep === null) return
        list.forceLayout()
        const top = list.originY - list.topMargin
        const end = list.originY + list.contentHeight + list.bottomMargin - list.height
        list.contentY = Math.max(top, Math.min(keep, Math.max(top, end)))
    }
    signal opened(var task)
    signal newTask()
    signal setFolder()

    // The heading's capitals start where the sidebar's "Tasks" does (Sidebar.qml: y 30, 17 px), so the window's top
    // edge reads as one line whatever the font: a capital's top is its ascent less the room above it in the font
    FontMetrics { id: sideName; font.family: page.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    FontMetrics { id: headName; font: heading.font }
    readonly property real sideCapTop: sideName.ascent + sideName.tightBoundingRect("T").y
    readonly property real headCapTop: headName.ascent + headName.tightBoundingRect("T").y
    Text {
        id: heading
        x: page.c.pad + 16; y: 30 + page.sideCapTop - page.headCapTop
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
        // Out to the left by the row's inset: the status ring lines up with the heading's letters, and the row's
        // highlight hangs out past them
        anchors.leftMargin: page.c.pad - 22; anchors.rightMargin: page.c.pad - 16
        clip: true
        currentIndex: page.current
        boundsBehavior: Flickable.StopAtBounds
        bottomMargin: 24
        TouchScroll { view: list }
        // Upcoming's headings: Overdue, the next days by name, then Later (Status.shown)
        section.property: page.view.kind === "upcoming" ? "section" : ""
        section.delegate: Text {
            required property string section
            width: list.width
            height: section ? (y > 10 ? 52 : 34) : 0
            leftPadding: 38
            verticalAlignment: Text.AlignBottom
            bottomPadding: 6
            text: section
            font.family: page.c.font; font.pixelSize: 12; font.weight: Font.DemiBold; font.letterSpacing: 0.4
            color: section === "Overdue" ? page.c.danger : page.c.faint
        }
        // The picked row stays in sight as the keys move it
        onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
        Component.onCompleted: model = page.tasks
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
            : page.view.kind === "upcoming" ? "Nothing has a due. w on a task gives it one."
            : page.view.kind === "done" ? "Nothing done yet."
            : "No tasks here yet. New task (n) adds one."
        font.family: page.c.font; font.pixelSize: 14
        color: page.c.faint
    }
}
