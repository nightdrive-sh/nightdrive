import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A view of the sidebar: its name big, a line under it (how many, and a project's folder), New task at the right (and
// a project's menu: Rename, Delete, its folder), then the tasks as thick rows (TaskLine). ↑ ↓ or j k move, ⏎ opens
// (shell.qml's keys). The search shows its field (SearchBar) in the heading's place.
Item {
    id: page
    required property var c
    property var view: ({})
    property var tasks: []            // the view's (Status.shown)
    property var every: []            // all of them, for the counts of tasks inside a task
    property var states: ({})
    property var looks: ({})          // {list id: {icon, color}} (#3882)
    property string folder: ""
    property int current: 0
    property bool active: true        // the keys are in the list, not the sidebar: its picked row is framed, else marked
    property var mover: null          // Reorder: a row dragged to another place
    property var dragOut: null        // TaskDrag: a row dragged out of the window
    property string query: ""
    // The clock for a working row's duration (Status.duration, #3899): a minute's step shows within 10 s
    property real now: Date.now()
    Timer { interval: 10000; repeat: true; running: page.visible; onTriggered: page.now = Date.now() }
    readonly property alias listView: list
    readonly property alias searchBar: search
    readonly property bool searching: view.kind === "search"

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
    signal projectMenu(Item anchor)
    signal togglePm()                 // the project manager beside the list (PmPane, #3886)
    property bool pmOn: false
    signal searchEdited(string text)
    signal searchToList()
    signal searchClosed()

    // The heading's capitals start where the sidebar's "Tasks" does (Sidebar.qml: y c.top, 17 px), so the window's top
    // edge reads as one line whatever the font: a capital's top is its ascent less the room above it in the font
    FontMetrics { id: sideName; font.family: page.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    FontMetrics { id: headName; font: heading.font }
    readonly property real sideCapTop: sideName.ascent + sideName.tightBoundingRect("T").y
    readonly property real headCapTop: headName.ascent + headName.tightBoundingRect("T").y
    // A project's own icon in its colour before its name (#3882), the size of the name's capitals
    readonly property var look: page.view.kind === "list" ? page.looks[page.view.id] || ({}) : ({})
    Text {
        id: headIcon
        visible: !page.searching && !!page.look.icon
        x: page.c.pad + 16
        anchors.verticalCenter: heading.verticalCenter
        text: Icons.g(page.look.icon || "folder")
        font.family: Icons.familyLight; font.pixelSize: Math.round(page.c.titleSize * 0.95)
        color: page.look.color || page.c.dim
    }
    Text {
        id: heading
        x: page.c.pad + 16 + (headIcon.visible ? headIcon.width + 12 : 0)
        y: page.c.top + page.sideCapTop - page.headCapTop
        visible: !page.searching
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
        visible: !page.searching
        // A long folder is cut in its middle, so the count and the folder's own name stay in sight (Jari, #3881)
        width: Math.min(implicitWidth, page.width - x - page.c.pad - 16)
        elide: Text.ElideMiddle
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
    SearchBar {
        id: search
        visible: page.searching
        c: page.c
        x: page.c.pad + 4
        width: Math.min(720, parent.width - 2 * page.c.pad - 8)
        anchors.verticalCenter: heading.verticalCenter
        anchors.verticalCenterOffset: 8
        query: page.query
        count: page.tasks.length
        onEdited: text => page.searchEdited(text)
        onToList: page.searchToList()
        onClosed: page.searchClosed()
    }
    // The project's manager (PmPane, #3886): shown, its glyph in the theme's colour
    AppIconButton {
        id: pmButton
        c: page.c
        anchors.right: more.left
        anchors.verticalCenter: heading.verticalCenter
        visible: page.view.kind === "list" && !page.searching
        glyph: "bot"; glyphSize: 17
        glyphColor: page.pmOn ? page.c.primary : page.c.dim
        hitSize: 44
        tip: page.pmOn ? "Hide the project manager" : "Project manager"
        keys: "⇧M"
        onClicked: page.togglePm()
    }
    AppIconButton {
        id: more
        c: page.c
        anchors.right: add.left; anchors.rightMargin: 6
        anchors.verticalCenter: heading.verticalCenter
        visible: page.view.kind === "list"
        glyph: "ellipsis"; glyphSize: 16
        hitSize: 44         // the touch guidelines' target (Jari, #3881); New task, declared after it, keeps its own edge
        // No tip (Jari, #3881): the menu it opens says what is in it
        onClicked: page.projectMenu(more)
    }
    Button {
        id: add
        c: page.c
        anchors.right: parent.right; anchors.rightMargin: page.c.pad + 16
        anchors.verticalCenter: heading.verticalCenter
        glyph: "plus"
        text: "New task"
        // In Needs you, Today and Upcoming too (Jari, #3881): there it asks for the project first (shell.qml pickProject)
        visible: page.view.kind !== "done" && !page.searching
        onClicked: page.newTask()
    }

    ListView {
        id: list
        anchors.top: sub.bottom; anchors.topMargin: page.c.compact ? 14 : 22
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        // Out to the left by the row's inset: the status ring lines up with the heading's letters, and the row's
        // highlight hangs out past them
        anchors.leftMargin: page.c.pad - 22; anchors.rightMargin: page.c.pad - 16
        clip: true
        currentIndex: page.current
        boundsBehavior: Flickable.StopAtBounds
        bottomMargin: 24
        TouchScroll { view: list }
        // Upcoming's and a project's headings: Overdue, the next days by name, then Later; a project's No due last
        // (Status.shown)
        // The search's, by project and Done
        section.property: page.view.kind === "upcoming" || page.view.kind === "list" || page.searching ? "section" : ""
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
            elide: Text.ElideRight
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
            selected: index === page.current && page.active
            marked: index === page.current && !page.active
            active: page.active
            showList: page.view.kind !== "list" && !page.searching
            look: page.looks[modelData.list_id] || ({})
            now: page.now
            mover: page.mover
            dragOut: page.dragOut
            row: index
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
        text: page.searching ? (page.query.trim() ? "Nothing found for “" + page.query.trim() + "”." : "Words in a task's title or note, or its number.")
            : page.view.kind === "needs" ? "Nothing waits for you. Claude's questions, its finished work and what a session waits on come here."
            : page.view.kind === "running" ? "Claude works on nothing now. A task whose session is at work comes here, from every project."
            : page.view.kind === "today" ? "Nothing due today."
            : page.view.kind === "upcoming" ? "Nothing has a due. w on a task gives it one."
            : page.view.kind === "done" ? "Nothing done yet."
            : "No tasks here yet. New task (n) adds one."
        font.family: page.c.font; font.pixelSize: 14
        color: page.c.faint
    }
}
