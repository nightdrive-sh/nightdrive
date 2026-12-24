import QtQuick
import qs
import qs.kit
import "Status.js" as Status
import "Kinds.js" as Kinds

// A view of the sidebar: its name big, a line under it (how many, and a project's folder), New task at the right (and
// a project's Actions and its menu: Rename, Delete, its folder; the Project Manager's toggle at the end), then the
// tasks as thick rows (TaskLine), the type filter at the list's top right. ↑ ↓ or j k move, ⏎ opens
// (shell.qml's keys). The search shows its field (SearchBar) in the heading's place.
Item {
    id: page
    required property var c
    property var view: ({})
    property var tasks: []            // the view's (Status.shown)
    property var quick: null          // QuickData: Quick tasks' rows, shown by QuickList in this view (#4489)
    readonly property bool quickView: view.kind === "quick" && quick !== null
    property var archived: []         // Archived's projects (Status.archivedRows), shown by ArchivedList in this view (#5910)
    readonly property bool archivedView: view.kind === "archived"
    readonly property alias archive: archivedList
    signal openProject(string id)
    signal unarchive(var row)
    signal archivedMenu(var row, Item anchor)
    property var states: ({})
    property var looks: ({})          // {list id: {icon, color}} (#3882)
    property string folder: ""
    property int current: 0
    property bool active: true        // the keys are in the list, not the sidebar: its picked row is framed, else marked
    property var mover: null          // Reorder: a row dragged to another place
    property var dragOut: null        // TaskDrag: a row dragged out of the window
    property var marks: null          // Marks: the rows marked for Ask, Ctrl D and d (#3928)
    property var cut: ({})            // CutTasks' ids: their rows faded until p moves them (#4125)
    property string query: ""
    // The clock for a working row's duration (Status.duration, #3899): a minute's step shows within 10 s
    property real now: Date.now()
    property string nowText: ""      // cli.py's "YYYY-MM-DDTHH:MM": Seen's button asks it of a due ahead (#4941)
    Timer { interval: 10000; repeat: true; running: page.visible; onTriggered: page.now = Date.now() }
    readonly property alias listView: list
    readonly property alias searchBar: search
    // f's button (#3898) stands at the list's top right (#5052): level with the first heading (#4400), or where the view's
    // rows have no headings (Today, Running, Needs you, Done) between the header's buttons and the list: it takes no
    // height, so the first row is right under the header (#5072). Only while there is something to filter or a filter to take off;
    // quick tasks have no type (#4489). f does as the button: nothing without it
    readonly property bool headed: list.section.property !== ""
    readonly property string firstSection: headed && tasks.length ? tasks[0].section || "" : ""
    readonly property bool filterShown: !loading && !headOnly && !quickView && !archivedView && (tasks.length > 0 || kindFilter !== "")
    // Its menu (KindMenu) hangs from it, or from its place while the list is scrolled away from its top
    readonly property Item filterItem: headed && filterButton.y < list.contentY ? filterSpot : filterButton
    property string kindFilter: ""                     // one type's tasks only (#3898): its button says which
    readonly property bool searching: view.kind === "search"
    // Until the first read has come (#4379): the view then is only a placeholder (Today) and its tasks not yet read,
    // so neither its name nor its empty words show, which looked like every task gone after a boot (a cold first read)
    property bool loading: false

    // Every read of the files gives a new array, and a ListView given a new model starts from the top again: in the same
    // view the scroll is kept through it (as the old window's ScrollHold, #3249); another view starts at its top
    readonly property string viewKey: (view.kind || "") + ":" + (view.id || "")
    property string modelKey: ""
    onTasksChanged: {
        const keep = viewKey === modelKey ? list.contentY : null
        modelKey = viewKey
        // The dragged row goes with the old rows, which Qt may give as its drop: the drag ends with nothing moved. A read
        // waits for the drop (Reads.held); this is another view picked by a key meanwhile, and the like (#4766)
        if (dragOut && dragOut.held) { if (mover) mover.cancel(); dragOut.leave() }
        list.model = tasks
        if (keep === null) { list.positionViewAtBeginning(); return }
        list.forceLayout()
        const top = list.originY - list.topMargin
        const end = list.originY + list.contentHeight + list.bottomMargin - list.height
        list.contentY = Math.max(top, Math.min(keep, Math.max(top, end)))
    }
    // The headings come or go with the view, perhaps after its tasks: the list would stay scrolled past the first (#5052)
    onHeadedChanged: list.positionViewAtBeginning()
    signal opened(var task)
    signal picked(int index)          // a Ctrl-click picks the row it marks
    signal copyNumber(var task)       // a row's number chip: copied, the row stays shut (#3916)
    signal openNumber(int n)          // a row's Waiting for #N (#4369): that task's page
    signal markDone(var task)         // a ready row's Done (#4054)
    signal seen(var task)             // a Needs you row's Seen (#4941)
    signal tryIt(var task, Item anchor)   // a row's Try and Land, while its branch waits to land (#4066)
    signal land(var task, string repo)
    signal toggleInner(var task)      // a row's count (0/8): its inner tasks open or closed under it (#4120)
    property var innerOpen: ({})      // InnerFold's open ones
    property string landingId: ""     // the task whose Land runs
    signal newTask()
    signal pickFilter()
    signal setFolder()
    signal projectMenu(Item anchor)
    // The sidebar hidden (a narrow window, or ⌘B): a button before the others shows it, so a mouse finds the views (#4191)
    property bool sidebarHidden: false
    signal showSidebar()
    signal togglePm()                 // the project manager beside the list (PmPane, #3886)
    property bool pmOn: false
    // The manager's column at the right (#4400): the header spans the window, its buttons over the column, while the
    // list, its search and empty words end before it. The column's top is level with the top of the first heading's
    // letters (listTop: the heading's 34 px, its text at the bottom, 6 under it)
    property real pmReserve: 0
    readonly property real listTop: list.y + 13
    // Narrow, the manager in the list's place (#4402): the header alone stays above it, so its toggle is always there
    property bool headOnly: false
    // This project's actions (#5013), how each stands (ActionRows.stand), and their menu under the button
    property var actions: []
    readonly property bool actionRuns: actions.some(a => a.running)
    readonly property bool actionFailed: actions.some(a => a.failed)
    signal actionsMenu(Item anchor)
    function openActions() { actionsMenu(actionsButton) }
    signal searchEdited(string text)
    signal searchToList()
    signal searchClosed()

    // The kit's page top, whose look came from here (#3885): the view's name (a project's icon in its colour before it,
    // #3882), how many and a project's folder under it, ⋯ and New task at the right. The search takes the name's place.
    readonly property var look: page.view.kind === "list" ? page.looks[page.view.id] || ({}) : ({})
    AppPageHeader {
        id: header
        width: parent.width
        c: page.c
        lift: 4             // beside the sidebar's 19 px logo (Jari, #3977)
        titleShown: !page.searching && !page.loading
        title: page.view.name || ""
        glyph: page.look.icon || ""
        glyphColor: page.look.color || page.c.dim
        // Only a folder shown is clicked to change it: the count alone opens nothing (#4134)
        clickableSubtitle: page.view.kind === "list" && !!page.folder
        onSubtitleClicked: page.setFolder()
        // A long folder is cut in its middle, so the count and the folder's own name stay in sight (Jari, #3881)
        subtitle: {
            if (page.loading) return ""
            if (page.quickView) { const q = page.quick.rows.length; return q ? q + (q === 1 ? " quick task" : " quick tasks") : "" }
            if (page.archivedView) { const a = page.archived.length; return a + (a === 1 ? " project" : " projects") }
            // The rows of their own: inner tasks open under their task aren't counted (#4120)
            const n = page.tasks.filter(t => !t.depth).length
            const m = page.marks ? page.marks.count : 0
            const count = (n === 0 ? "" : n + (n === 1 ? " task" : " tasks")) + (m ? ", " + m + " marked" : "")
            if (page.view.kind !== "list") return count
            // The worktree setting stays in the project's menu only: here it was noise (Jari, #3988). No folder, no
            // line about it either (Jari, #4134): the project's menu sets one, and a run asks for it when it needs one
            return [count, page.folder ? page.folder.replace(/^\/home\/[^/]+/, "~") : ""]
                   .filter(x => x).join("   ·   ")
        }
        AppHeaderButton {
            c: page.c
            visible: page.sidebarHidden && !page.searching
            glyph: "panel-left-open"
            hitSize: 44
            tip: "Views and projects"
            keys: "⌘B"
            onClicked: page.showSidebar()
        }
        // A pill as large as New task and the PM's beside it, on the same ground as New task (Jari, #4438: as an icon
        // button it was a small target)
        AppButton {
            id: more
            large: true
            c: page.c
            visible: page.view.kind === "list"
            glyph: "ellipsis"
            // No tip (Jari, #3881): the menu it opens says what is in it
            onClicked: page.projectMenu(more)
        }
        // What the project needs run by hand (#5013): a build, a deploy. Turns while one runs
        AppButton {
            id: actionsButton
            large: true
            c: page.c
            visible: page.view.kind === "list"
            compact: page.width < 640          // the name and New task need the room
            glyph: page.actionRuns ? "loader-circle" : "zap"
            glyphRotation: page.actionRuns ? Spin.angle : 0
            on: page.actionRuns
            label: "Actions"
            tip: labelShown ? "" : "Actions"
            keys: "⇧A"
            onClicked: page.openActions()
            // The shared turn's clock (Spin) runs only while a mark shown turns
            readonly property bool turns: visible && page.visible && page.actionRuns
            property bool counted: false
            function count(on) { if (on !== counted) { counted = on; Spin.users += on ? 1 : -1 } }
            onTurnsChanged: count(turns)
            Component.onCompleted: count(turns)
            Component.onDestruction: count(false)
            // Something to see in the menu: one that asks or has new tasks to build in the theme's colour, a failure's in red
            Rectangle {
                visible: page.actionFailed || page.actions.some(a => a.news || a.asks)
                anchors.right: parent.right; anchors.rightMargin: 4
                y: 3
                width: 7; height: 7; radius: 3.5
                color: page.actionFailed ? page.c.danger : page.c.primary
            }
        }
        AppButton {
            large: true
            id: add
            c: page.c
            glyph: "plus"
            label: "New task"
            compact: page.width < 480 && page.view.kind === "list"     // beside Actions: the name keeps some room
            tip: labelShown ? "" : "New task"
            keys: labelShown ? "" : "n"
            // In Needs you, Today and Upcoming too (Jari, #3881): there it asks for the project first (shell.qml pickProject)
            visible: page.view.kind !== "done" && !page.archivedView && !page.searching
            onClicked: page.newTask()
        }
        // The project's manager (PmPane, #3886): its own glyph as a toggle at the right end (#4400), lit while it shows,
        // quiet while hidden (Jari, #4402: the side panel glyph didn't read as the manager). The only way to it with
        // the mouse: the pane has no ✕ of its own
        AppButton {
            id: pmButton
            large: true
            c: page.c
            visible: page.view.kind === "list" && !page.searching
            on: page.pmOn
            quiet: !page.pmOn
            glyph: "bot"
            label: ""
            tip: page.pmOn ? "Hide the Project Manager" : "Project Manager"
            keys: "⌘J"
            tipAlign: "right"
            onClicked: page.togglePm()
        }
    }
    SearchBar {
        id: search
        visible: page.searching
        c: page.c
        x: page.c.pad + 4
        width: Math.min(720, parent.width - page.pmReserve - 2 * page.c.pad - 8)
        y: header.y + header.nameItem.y + (header.nameItem.height - height) / 2 + 8   // level with the name it stands for
        query: page.query
        count: page.tasks.filter(t => !t.depth).length     // its own rows, not inner ones opened under them (#4767)
        onEdited: text => page.searchEdited(text)
        onToList: page.searchToList()
        onClosed: page.searchClosed()
    }

    QuickList {
        visible: page.quickView && !page.headOnly
        anchors.fill: list
        c: page.c
        quick: page.quick || ({ rows: [], current: -1 })
        active: page.active
        onOpenNumber: n => page.openNumber(n)
    }
    ArchivedList {
        id: archivedList
        visible: page.archivedView && !page.headOnly
        anchors.fill: list
        c: page.c
        rows: page.archived
        active: page.active
        onOpened: row => page.openProject(row.id)
        onUnarchive: row => page.unarchive(row)
        onMenu: (row, anchor) => page.archivedMenu(row, anchor)
    }
    ListView {
        id: list
        visible: !page.headOnly && !page.quickView && !page.archivedView
        anchors.top: header.bottom; anchors.topMargin: page.c.compact ? 14 : 22
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        // Out to the left by the row's inset: the status ring lines up with the heading's letters, and the row's
        // highlight hangs out past them
        anchors.leftMargin: page.c.pad - 22; anchors.rightMargin: page.c.pad - 16 + page.pmReserve
        clip: true
        currentIndex: page.current
        boundsBehavior: Flickable.StopAtBounds
        bottomMargin: 24
        TouchScroll { view: list }
        // A plain click on the free space lets go of the marks (#4949)
        AppBlankTap { view: list; onBlank: if (page.marks) page.marks.clear() }
        // Upcoming's and a project's headings: Overdue, the next days by name, then Later; a project's No due last
        // (Status.shown)
        // The search's, by project and Done
        section.property: page.view.kind === "upcoming" || page.view.kind === "list" || page.searching ? "section" : ""
        // 14 px: a step above the rows' 13 px details, so the days stand out without competing with titles (#3995)
        section.delegate: Item {
            id: heading
            required property string section
            width: list.width
            height: section ? (y > 10 ? 52 : 34) : 0
            Text {
                anchors.fill: parent
                anchors.rightMargin: page.filterShown && heading.section === page.firstSection ? filterButton.width + 24 : 0
                leftPadding: 38
                verticalAlignment: Text.AlignBottom
                bottomPadding: 6
                text: heading.section
                font.family: page.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold; font.letterSpacing: 0.3
                color: heading.section === "Overdue" ? page.c.danger : page.c.faint
                elide: Text.ElideRight
            }
        }
        // The picked row stays in sight as the keys move it
        onCurrentIndexChanged: {
            if (currentIndex === 0) positionViewAtBeginning()       // what is above the first row too
            else if (currentIndex > 0) positionViewAtIndex(currentIndex, ListView.Contain)
        }
        Component.onCompleted: model = page.tasks
        delegate: TaskLine {
            required property var modelData
            required property int index
            width: list.width
            c: page.c
            task: modelData
            st: page.states[modelData.id] || { kind: "", last: "" }
            inner: st.inner || ({ total: 0, done: 0 })      // counted with the states, once for every row
            selected: index === page.current && page.active
            marked: index === page.current && !page.active
            checked: page.marks !== null && page.marks.ids[modelData.id] === true
            cut: page.cut[modelData.id] === true
            active: page.active
            showList: page.view.kind !== "list" && !page.searching
            look: page.looks[modelData.list_id] || ({})
            dueText: Status.dueText(modelData, page.view.kind)
            strike: page.view.kind !== "done"
            now: page.now
            mover: page.mover
            dragOut: page.dragOut
            row: index
            onOpened: page.opened(modelData)
            onCopyNumber: page.copyNumber(modelData)
            onOpenNumber: n => page.openNumber(n)
            onMarkDone: page.markDone(modelData)
            seeable: page.view.kind === "needs" && Status.seeable(modelData, st, page.nowText)
            onSeen: page.seen(modelData)
            onTryIt: anchor => page.tryIt(modelData, anchor)
            onLand: repo => page.land(modelData, repo)
            depth: modelData.depth || 0
            nested: modelData.nested || 0
            expanded: page.innerOpen[modelData.id] === true
            onToggleInner: page.toggleInner(modelData)
            landing: page.landingId === modelData.id
            onToggleMark: { page.picked(index); page.marks.toggleAt(index) }
            onMarkTo: add => page.marks.markTo(index, add)
        }
    }

    // f (#3898): a quiet glyph while every type shows; the type's name in its tint while only its tasks do. With headings
    // it is in the list's content, so it scrolls with the first one; without, in the page, right over the first row
    // (#5072), 20 px under New task (Jari: nearer it was too close); a compact page has less room, so there it goes as
    // low as it can, its end in the 3 px the row's ground leaves at its top. Less high than in a list, to fit. Its right
    // edge is under the header's buttons' (the list reaches 32 px further, for the rows' highlight)
    AppButton {
        id: filterButton
        parent: page.headed ? list.contentItem : page
        c: page.c
        visible: page.filterShown
        z: 3
        height: page.headed ? implicitHeight : 24
        x: (page.headed ? 0 : list.x) + list.width - 32 - width
        y: page.headed ? list.originY + 33 - height : list.y + (page.c.compact ? 2 : -2) - height
        quiet: page.kindFilter === ""
        on: page.kindFilter !== ""
        glyph: (Kinds.of(page.kindFilter) || {}).icon || "list-filter"
        label: page.kindFilter ? "Only " + Kinds.of(page.kindFilter).plural.toLowerCase() : ""
        tip: page.kindFilter ? "" : "Only bugs, features or ideas"
        keys: page.kindFilter ? "" : "F"
        onClicked: page.pickFilter()
    }

    // f's place while its button is scrolled out of the list (filterItem): its menu opens at the list's top right
    Item {
        id: filterSpot
        x: list.x + list.width - 32 - width; y: list.y + 5
        width: 28; height: 28
    }

    // Empty: what the view says, and where a key fills it, that key as a cap and a word to click (#4038): a list's
    // "[n] New task", a type filter's "[f] Every type", as the key sheet shows keys, instead of a sentence about the key
    Column {
        readonly property bool filtered: page.kindFilter !== "" && !page.quickView && (!page.searching || page.query.trim() !== "")
        readonly property bool plain: !filtered && !page.searching && ["needs", "quick", "running", "today", "upcoming", "done"].indexOf(page.view.kind) < 0
        anchors.centerIn: list
        visible: (page.quickView ? page.quick.rows.length === 0 : page.tasks.length === 0) && !page.archivedView && !page.loading && !page.headOnly
        spacing: 14

        AppEmpty {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: text !== ""
            room: list.width - 40
            c: page.c
            text: parent.filtered ? "No " + Kinds.of(page.kindFilter).plural.toLowerCase() + " here."
                : page.searching ? (page.query.trim() ? "Nothing found for “" + page.query.trim() + "”." : "Words in a task's title or note, or its number.")
                : page.view.kind === "needs" ? "Nothing waits for you. Claude's questions, its finished work and what a session waits on come here."
                : page.view.kind === "quick" ? "Nothing to come back to. A notification's Later and the steps Claude leaves you come here."
                : page.view.kind === "running" ? "No session runs now. A task whose session works or asks you something comes here, from every project."
                : page.view.kind === "today" ? "Nothing due today."
                : page.view.kind === "upcoming" ? "Nothing has a due. w on a task gives it one."
                : page.view.kind === "done" ? "Nothing done yet."
                : ""
        }
        AppKeyAction {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: parent.filtered || parent.plain
            c: page.c
            keys: parent.filtered ? "f" : "n"
            label: parent.filtered ? "Every type" : "New task"
            pixelSize: Theme.size.text
            onClicked: parent.filtered ? page.pickFilter() : page.newTask()
        }
    }

    // The first read under way: a turn and a word, after a moment, so a warm read (well under a second) shows nothing
    Row {
        anchors.centerIn: list
        visible: page.loading && loadingShown.done && !page.headOnly
        spacing: 8
        Spinner { c: page.c; running: parent.visible; glyphSize: 15; anchors.verticalCenter: parent.verticalCenter }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: "Reading the tasks…"
            color: page.c.dim; font.family: page.c.font; font.pixelSize: Theme.size.text
        }
    }
    Timer {
        id: loadingShown
        property bool done: false
        interval: 400; running: page.loading && !done
        onTriggered: done = true
    }
}
