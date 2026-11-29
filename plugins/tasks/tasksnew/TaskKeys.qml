import QtQuick

// TasksNew's keys, as Files has them (plugins/files/app/FileKeys.qml): yazi's letters and the desktop's ⌘ keys side by
// side, so the same fingers work in both apps. g starts a pair (gg: the first task). press(e) does what e asks and
// answers whether it was one of these; the window passes on the rest. In the sidebar (Tab) the moving keys pick its
// views; on a task's page the keys act on that task, and m puts them in the field that writes to its session.
QtObject {
    id: root
    required property var app
    property bool gPending: false
    readonly property Timer gTimer: Timer { interval: 800; onTriggered: root.gPending = false }

    function press(e) {
        const a = app, k = e.key, t = e.text
        // ⌘: Hyprland turns only some ⌘ keys into Ctrl (⌘C ⌘Z ⌘F …, bindings.lua); the rest come as Meta, so either is ⌘
        const ctrl = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const shift = (e.modifiers & Qt.ShiftModifier) !== 0
        const enter = k === Qt.Key_Return || k === Qt.Key_Enter
        const task = a.openTask || a.picked()

        // ⌘C comes as Ctrl+Insert (bindings.lua: copy in every app, terminals too)
        if (ctrl || (k === Qt.Key_Insert && !shift)) {
            if (k === Qt.Key_C || k === Qt.Key_Insert) a.copyNumber(task)
            else if (k === Qt.Key_Z) a.undo()
            else if (k === Qt.Key_R) a.load()
            else if (k === Qt.Key_B) a.sidebarChoice = !a.sidebarShown
            else if (k === Qt.Key_Backspace || k === Qt.Key_Delete) a.trash(task)
            else return false
            return true
        }

        // A task's page: its buttons' keys, and back to the list
        if (a.openTask) {
            if (k === Qt.Key_Escape || k === Qt.Key_Left || k === Qt.Key_Backspace || t === "h") a.openId = ""
            else if (enter) a.start("do")              // the strong button: Do task, Continue, Go to session or Stop
            else if (t === "p") a.start("plan")
            else if (t === "x") a.toggleDone(task)
            else if (t === "m" || t === "i") a.focusMessage()
            else return common(e, task)
            return true
        }

        if (gPending) {
            gPending = false; gTimer.stop()
            if (t === "g") { a.moveTo(0); return true }
        }
        if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { a.switchPane(); return true }

        // The sidebar: j k pick the view above or below at once, as its rows are few; ⏎ l or Esc go back to the tasks
        if (a.pane === "side") {
            if (k === Qt.Key_Down || t === "j") a.sideMove(1)
            else if (k === Qt.Key_Up || t === "k") a.sideMove(-1)
            else if (enter || k === Qt.Key_Right || k === Qt.Key_Escape || t === "l" || t === "h") a.pane = "list"
            else return false
            return true
        }

        if (k === Qt.Key_Down || t === "j") a.move(1)
        else if (k === Qt.Key_Up || t === "k") a.move(-1)
        else if (k === Qt.Key_PageDown) a.move(a.page())
        else if (k === Qt.Key_PageUp) a.move(-a.page())
        else if (k === Qt.Key_Home) a.moveTo(0)
        else if (k === Qt.Key_End || t === "G") a.moveTo(a.shown.length - 1)
        else if (t === "g") { gPending = true; gTimer.restart() }
        else if (enter || k === Qt.Key_Right || t === "l" || t === "o") { if (task) a.open(task) }
        else if (t === "a" || t === "n") a.newTask()
        else if (t === "p") { if (task) { a.open(task); a.start("plan") } }
        else if (t === "x") a.toggleDone(task)
        else if (k >= Qt.Key_1 && k <= Qt.Key_9 && k - Qt.Key_1 < a.sources.length) a.pickSource(k - Qt.Key_1)
        else return common(e, task)
        return true
    }

    // The same in the list and on a page: what changes the task itself
    function common(e, task) {
        const a = app, k = e.key, t = e.text
        if (t === "y") a.copyNumber(task)
        else if (t === "r" || k === Qt.Key_F2) a.rename(task)
        else if (t === "d" || k === Qt.Key_Delete) a.trash(task)
        else if (t === "T") a.terminal(task)
        else if (t === "e") a.editNote(task)
        else if (t === "w") a.editDue(task)
        else if (t === "!") a.edits.togglePriority(task)
        else if (t === "z") a.edits.later(task)
        else return false
        return true
    }

    // For the key sheet (KeySheet in shell.qml)
    readonly property var groups: [
        { title: "Moving", keys: [["↑ ↓  j k", "Previous, next task"], ["gg  G", "First, last"],
                                  ["→ ⏎  l  o", "Open the task's page"], ["← ⌫  h  Esc", "Back to the list"],
                                  ["Tab", "Sidebar, tasks (j k pick a view there)"], ["1 … 9", "Needs you, Today, Upcoming, the projects, Done"],
                                  ["⌘B", "The sidebar"], ["⌘R", "Read the tasks again"]] },
        { title: "Claude", keys: [["⏎ {on a page}", "Do task, Continue, or Stop while it works"], ["p", "Create plan: Claude asks first"],
                                  ["m  i", "Write to the session (Esc: back to the keys)"], ["T", "The session in a terminal of its own"]] },
        { title: "Changing", keys: [["a  n", "New task in this project"], ["x", "Done, or open again"],
                                    ["y  ⌘C", "Copy the number (#42)"], ["r  F2", "Rename"],
                                    ["d  ⌘⌫", "To the trash (Undo in the message)"], ["⌘Z", "Undo"]] },
        { title: "Note, due", keys: [["e", "Write the note (Markdown; ⌘S saves, Esc leaves)"],
                                     ["w", "Due and priority (a day typed or picked, ↓ its month)"],
                                     ["!", "High priority, or back to normal"], ["z", "Later: an hour on, or tomorrow"]] }
    ]
}
