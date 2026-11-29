import QtQuick
import qs
import "Status.js" as Status

// A task's own page (PLAN.md › The window): back to the list, the buttons, its number (a click copies it), title and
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
    signal work()          // Do task, Continue or Go to session, by the state
    signal toggleDone()
    signal toggleBox(int k)
    signal openNumber(int n)
    signal openTask(var task)
    signal addInside()
    signal send(string text)

    readonly property string workLabel: st.address ? "Go to session" : task.session ? "Continue" : "Do task"

    // The bar: back on the left, the buttons on the right
    Button {
        id: backButton
        c: page.c
        x: page.c.pad - 8; y: 22
        quiet: true
        glyph: "chevron-left"
        text: page.backTo
        onClicked: page.back()
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: page.c.pad
        anchors.verticalCenter: backButton.verticalCenter
        spacing: 10
        Button {
            c: page.c
            glyph: "lightbulb"
            text: "Create plan"
            enabled: !page.task.done && !page.st.address
            onClicked: page.plan()
        }
        Button {
            c: page.c
            strong: true
            glyph: page.st.address ? "square-arrow-out-up-right" : "play"
            text: page.workLabel
            busy: page.starting
            enabled: !page.task.done
            onClicked: page.work()
        }
        Button {
            c: page.c
            quiet: true
            glyph: page.task.done ? "rotate-ccw" : "check"
            text: page.task.done ? "Open again" : "Done"
            onClicked: page.toggleDone()
        }
    }

    // The heading
    Column {
        id: head
        x: page.c.pad + 4
        anchors.top: backButton.bottom; anchors.topMargin: 26
        width: parent.width - 2 * page.c.pad - 8
        spacing: 12
        Row {
            spacing: 12
            NumberChip {
                c: page.c
                big: true
                number: page.task.number || 0
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: [page.task.list, page.task.due_label].filter(x => x).join("   ·   ")
                font.family: page.c.font; font.pixelSize: 13
                color: page.task.overdue ? page.c.danger : page.c.dim
            }
        }
        Text {
            width: parent.width
            text: page.task.title || ""
            wrapMode: Text.Wrap
            font.family: page.c.font
            font.pixelSize: page.c.titleSize
            font.weight: Font.DemiBold
            font.letterSpacing: -0.4
            lineHeight: 1.1
            color: page.c.title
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
    }

    // The note beside the conversation; under each other in a narrow window
    readonly property bool wide: width >= 980
    NoteView {
        id: note
        c: page.c
        task: page.task
        inner: page.inner
        states: page.states
        x: page.c.pad + 4
        anchors.top: head.bottom; anchors.topMargin: 30
        width: page.wide ? (parent.width - 2 * page.c.pad) * 0.52 : parent.width - 2 * page.c.pad - 8
        height: page.wide ? parent.height - y - 24 : Math.min(contentHeight, (parent.height - y) * 0.4)
        onToggleBox: k => page.toggleBox(k)
        onOpenNumber: n => page.openNumber(n)
        onOpenTask: t => page.openTask(t)
        onAddInside: page.addInside()
    }
    Thread {
        c: page.c
        lines: page.lines
        kind: page.st.kind
        hasSession: !!page.task.session
        x: page.wide ? note.x + note.width + 36 : note.x
        y: page.wide ? note.y - 6 : note.y + note.height + 20
        width: page.wide ? parent.width - x - page.c.pad : note.width
        height: parent.height - y - 24
        onSend: text => page.send(text)
    }
}
