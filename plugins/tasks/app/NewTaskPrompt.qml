import QtQuick
import qs
import qs.kit

// New task's question (TaskEdits.add): its title in the kit's prompt, ⏎ adds, ⇧⏎ adds and does it (#3922), both as
// buttons under the field. Under the title its due (#3911): today, or the view's own day, as a button that opens the
// quick days of w (DueMenu: Today, Tomorrow…, Pick a day…, No due), Tab too, so it can be changed or taken away before
// the task is added. Nothing is saved until then: the menu and the month hand their pick back here. A picture pasted
// (⌘V) in the title's field (#3937) shows under it, kept in Tasks' own folder until the task is added, then attached
// to it (TaskEdits.add); Esc takes it away again.
Item {
    id: root
    required property QtObject c
    required property var edits         // TaskEdits: dayLabel
    property string today: ""
    property var due: null              // {day, time} or null: no due
    property var then: null
    property var alt: null
    property var toast: null
    property bool answered: false
    readonly property bool shown: prompt.visible
    signal closed()
    anchors.fill: parent

    function open(title, due, then, alt) {
        root.due = due
        root.then = then
        root.alt = alt
        root.answered = false
        prompt.ask(title, "", text => { if (text) root.then(text, root.due, root.take()) }, -1, "",
                   text => { if (text) root.alt(text, root.due, root.take()) })
    }
    // The pictures' paths go with the new task, the row empties without removing them
    function take() {
        answered = true
        const paths = pastes.files.map(f => f.path)
        pastes.files = []
        return paths
    }
    function label() {
        if (!due) return "No due"
        return edits.dayLabel(due.day, today) + (due.time ? " " + due.time : "")
    }
    function pickDue() {
        // The menu reads a task: this one is a draft with only its day
        dueMenu.open(dueButton, { due: due ? due.day : "" }, d => root.due = d)
    }
    function back() { if (prompt.visible && !popup.shown) prompt.input.forceActiveFocus() }

    AppPrompt {
        id: prompt
        c: root.c
        altLabel: "Add and do"
        onClosed: { if (!root.answered) pastes.discard(); root.closed() }
        paste: (field, e) => {
            if (!pastes.isPaste(e)) return false
            pastes.paste(field)
            return true
        }
        // The field passes on the keys it doesn't use: Tab opens the due's days
        Keys.onPressed: e => {
            if (e.key !== Qt.Key_Tab) return
            root.pickDue()
            e.accepted = true
        }

        Row {
            spacing: 10
            AppButton {
                id: dueButton
                c: root.c
                glyph: "calendar"
                label: root.label()
                quiet: !root.due
                tip: "Change the due"
                keys: "Tab"
                tipAlign: "left"
                onClicked: root.pickDue()
            }
        }
        PasteBox {
            id: pastes
            width: parent.width
            c: root.c
            toast: root.toast
        }
    }
    DuePopup { id: popup; c: root.c; edits: root.edits; onClosed: Qt.callLater(root.back) }
    DueMenu {
        id: dueMenu
        c: root.c
        edits: root.edits
        popup: popup
        today: root.today
        onClosed: Qt.callLater(root.back)
    }
}
