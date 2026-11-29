import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A task's own page (PLAN.md › The window): back to the list, the buttons, its title, number (a click copies it) and
// what its session is doing; under them the note and the tasks inside it (NoteView) beside Claude's conversation
// (Thread). Create plan, Do task (Continue, Go to session) and Done are shell.qml's to do.
Item {
    id: page
    required property var c
    property var task: ({})
    property var st: ({ kind: "", last: "", address: "" })
    property var inner: []
    property var states: ({})
    property var lines: []
    property string backTo: ""
    property bool starting: false
    signal back()
    signal plan()
    signal work()          // Do task, Continue, Go to session or Stop, by the state
    signal terminal()      // the session in a terminal of its own
    signal permit(bool allow, var chosen)   // Allow or Deny what the turn waits for, or a question's answers
    signal toggleDone()
    signal toggleBox(int k)
    signal openNumber(int n)
    signal openTask(var task)
    signal addInside()
    signal send(string text)
    signal leaveField()            // Esc in the message field: the keys go back to the window
    signal editDue()               // DuePanel: the due and priority
    signal later()                 // as the notification's Later
    signal saveNote(string text)

    // The note being written (NoteEdit, #3874) in the place of NoteView; shell.qml's save answers with noteSaved
    property bool editing: false
    function editNote() {
        if (!task.id) return
        pane = 0
        editing = true
        noteEdit.start(task.note || "")
    }
    function noteSaved(ok) {
        noteEdit.busy = false
        if (ok) { editing = false; leaveField() }
    }

    // m: the keys into the message field, on the conversation's side of a narrow page
    function focusMessage() { pane = 1; thread.focusField() }

    // A turn running inside Tasks: Stop; a terminal showing the session: Go to session
    readonly property string workLabel: st.running ? "Stop" : st.address ? "Go to session" : task.session ? "Continue" : "Do task"
    // A narrow page: Back, Create plan and Done keep their glyphs alone, the heading is smaller, and the note and the
    // conversation take turns (a switch) instead of squeezing each other
    readonly property bool narrow: width < 620
    readonly property bool wide: width >= 980
    // Wide: the task's number, title, state and note in the left column, Claude's conversation in the right one
    readonly property real leftWidth: (width - 2 * c.pad) * 0.52
    property int pane: 0                    // narrow: 0 the note, 1 Claude
    onTaskChanged: if (task.id !== shownId) { shownId = task.id || ""; pane = 0; editing = false }
    property string shownId: ""

    // The bar: back on the left, the buttons on the right
    Button {
        id: backButton
        c: page.c
        x: page.c.pad - 8; y: 22
        quiet: true
        glyph: "chevron-left"
        text: page.narrow ? "" : page.backTo
        onClicked: page.back()
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: page.c.pad
        anchors.verticalCenter: backButton.verticalCenter
        spacing: 10
        Button {
            c: page.c
            glyph: "lightbulb"
            text: page.narrow ? "" : "Create plan"
            enabled: !page.task.done && !page.st.address && !page.st.running
            onClicked: page.plan()
        }
        Button {
            c: page.c
            strong: true
            glyph: page.st.running ? "square" : page.st.address ? "square-arrow-out-up-right" : "play"
            text: page.workLabel
            busy: page.starting
            enabled: !page.task.done || page.st.running
            onClicked: page.work()
        }
        // What the window doesn't do: the session in a terminal (T), once it has one and no turn runs here
        Button {
            visible: !!page.task.session && !page.st.address
            c: page.c
            quiet: true
            glyph: "square-terminal"
            text: page.narrow || !page.wide ? "" : "Terminal"
            enabled: !page.st.running
            onClicked: page.terminal()
        }
        // Later, as the notification's: an hour on, or tomorrow for a day without a time (z)
        Button {
            visible: !page.task.done
            c: page.c
            quiet: true
            glyph: "alarm-clock"
            text: page.wide ? "Later" : ""
            onClicked: page.later()
        }
        Button {
            c: page.c
            quiet: true
            glyph: page.task.done ? "rotate-ccw" : "check"
            text: page.narrow ? "" : page.task.done ? "Open again" : "Done"
            onClicked: page.toggleDone()
        }
    }

    // The heading
    Column {
        id: head
        x: page.c.pad + 4
        anchors.top: backButton.bottom; anchors.topMargin: page.narrow ? 18 : 26
        width: page.wide ? page.leftWidth : parent.width - 2 * page.c.pad - 8
        spacing: 12
        Text {
            width: parent.width
            text: page.task.title || ""
            wrapMode: Text.Wrap
            font.family: page.c.font
            font.pixelSize: page.narrow ? page.c.titleSize - 6 : page.c.titleSize
            maximumLineCount: page.wide ? 6 : 3
            elide: Text.ElideRight
            font.weight: Font.DemiBold
            font.letterSpacing: -0.4
            lineHeight: 1.1
            color: page.c.title
        }
        // The number, project and due under the title (#3875; was over it)
        Row {
            spacing: 12
            NumberChip {
                c: page.c
                big: true
                number: page.task.number || 0
                anchors.verticalCenter: parent.verticalCenter
            }
            // The project, the due and a priority that isn't normal; a click (or w) changes the due and priority
            Text {
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.StyledText
                text: [page.task.list,
                       page.task.due_label ? (page.task.overdue ? `<font color="${page.c.danger}">${page.task.due_label}</font>` : page.task.due_label)
                                           : page.task.done ? "" : `<font color="${page.c.faint}">Add a due</font>`,
                       page.task.priority === "high" ? `<font color="${page.c.accent}">High priority</font>`
                       : page.task.priority === "low" ? "Low priority" : ""].filter(x => x).join("&nbsp;&nbsp;&nbsp;·&nbsp;&nbsp;&nbsp;")   // StyledText would fold plain spaces into one
                font.family: page.c.font; font.pixelSize: 13
                color: dueHover.hovered ? page.c.text : page.c.dim
                HoverHandler { id: dueHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: page.editDue() }
            }
        }
        Row {
            visible: page.st.kind !== ""
            spacing: 10
            StatusMark { c: page.c; kind: page.st.kind; anchors.verticalCenter: parent.verticalCenter }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: Status.label(page.st.kind)
                font.family: page.c.font; font.pixelSize: 13; font.weight: Font.Medium
                color: page.st.kind === "asking" ? page.c.danger : page.st.kind === "permission" ? page.c.warning
                     : page.st.kind === "closed" ? page.c.dim : page.c.primary
            }
        }
        // Why it waits for you, as a session said (track.py): the decision or the yes it needs
        Row {
            visible: !!page.task.waiting && !page.task.done
            width: parent.width
            spacing: 10
            Text {
                id: waitsLabel
                text: "Waits for you"
                font.family: page.c.font; font.pixelSize: 13; font.weight: Font.Medium
                color: page.c.primary
            }
            Text {
                width: parent.width - waitsLabel.width - parent.spacing
                text: page.task.waiting || ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.family: page.c.font; font.pixelSize: 13
                color: page.c.dim
            }
        }
    }

    // Not wide: the note and the conversation take turns
    AppSegments {
        id: panes
        visible: !page.wide
        c: page.c
        x: page.c.pad + 4
        anchors.top: head.bottom; anchors.topMargin: 22
        options: [{ label: "Note", glyph: "notebook-text" }, { label: "Claude", glyph: "message-circle" }]
        current: page.pane
        onPicked: i => page.pane = i
    }
    // The note beside the conversation
    NoteView {
        id: note
        c: page.c
        task: page.task
        inner: page.inner
        states: page.states
        x: page.c.pad + 4
        visible: (page.wide || page.pane === 0) && !page.editing
        anchors.top: page.wide ? head.bottom : panes.bottom; anchors.topMargin: page.wide ? 30 : 20
        width: page.wide ? page.leftWidth : parent.width - 2 * page.c.pad - 8
        height: parent.height - y - 24
        onToggleBox: k => page.toggleBox(k)
        onOpenNumber: n => page.openNumber(n)
        onOpenTask: t => page.openTask(t)
        onAddInside: page.addInside()
        onEditNote: page.editNote()
    }
    NoteEdit {
        id: noteEdit
        c: page.c
        visible: page.editing && (page.wide || page.pane === 0)
        x: note.x; y: note.y
        width: note.width; height: note.height
        onSave: text => page.saveNote(text)
        onCancel: { page.editing = false; page.leaveField() }
    }
    Thread {
        id: thread
        c: page.c
        lines: page.lines
        kind: page.st.kind
        hasSession: !!page.task.session
        visible: page.wide || page.pane === 1
        x: page.wide ? note.x + note.width + 36 : note.x
        y: page.wide ? head.y : note.y          // wide: its own column from the top, beside the task's details
        width: page.wide ? parent.width - x - page.c.pad : note.width
        height: parent.height - y - 24
        onSend: text => page.send(text)
        onLeave: page.leaveField()
        ask: page.st.ask || null
        onAnswered: (allow, chosen) => page.permit(allow, chosen)
    }
}
