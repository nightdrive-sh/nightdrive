import QtQuick
import qs
import qs.kit

// The open message's header, at the top of what scrolls: its title, large and whole, then who sent it and when, and the
// sender's own buttons: its session (to go back to it) and its task, which the message needs no button of its own for,
// then Make a task (#3955: Tasks' New task with its title, text and pictures), which once done is the made task's #N.
// A message neither from a Claude session nor an app says so in the danger colour: nothing says who left it, so its buttons deserve a second look.
Column {
    id: root
    required property QtObject c
    property var message: null           // Store.message
    signal press(string which)           // "session", "task", "make" or "made" (config/inbox/press.py)
    spacing: 8
    readonly property var sender: message ? message.sender || {} : ({})
    readonly property var from: message ? message.from || {} : ({})

    Text {
        width: parent.width
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        text: root.message ? root.message.title : ""
        font.family: root.c.font; font.pixelSize: root.c.titleSize; font.weight: Theme.weight.demibold; font.letterSpacing: -0.4     // the pages' heading, as Tasks' and Mail's (#3977)
        lineHeight: 1.1
        color: root.c.title
    }
    // Who, then when (the update's time when it was added to): wrapped as a line of words in a narrow view
    Flow {
        width: parent.width
        spacing: 12
        Text {
            id: fromText
            width: Math.min(implicitWidth, root.width)
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: (root.sender.kind === "other" ? root.sender.short : root.sender.label) || ""
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.sender.kind === "other" ? root.c.danger : root.c.dim
        }
        Text {
            textFormat: Text.PlainText
            text: !root.message ? "" : Regional.format(new Date(root.message.updated || root.message.at), "medium")
                + "  " + Regional.format(new Date(root.message.updated || root.message.at), "time")
                + (root.message.updated && root.message.updated !== root.message.at ? "  (added to)" : "")
            font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.c.faint
        }
    }
    Text {
        visible: root.sender.kind === "other"
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: "Not from a Claude session or an app: look at what its buttons do before you press them."
        font.family: root.c.font; font.pixelSize: Theme.size.caption; color: root.c.danger
    }
    Row {
        visible: !!root.message
        spacing: 8
        topPadding: 2
        AppButton {
            visible: root.from.kind === "claude"
            readonly property string away: root.message ? root.message.elsewhere || "" : ""
            opacity: away ? 0.5 : 1         // its session is on the computer it was left on (#3513)
            c: root.c; glyph: "bot"; label: "Session"; tipAlign: "left"
            tip: away ? "The session is on " + away + ", where it was left"
                      : "Go back to the session that left it (its terminal, or resumed in a new one)"
            onClicked: root.press("session")
        }
        AppButton {
            visible: !!(root.message && root.message.task)
            c: root.c; glyph: "list-checks"; label: root.message && root.message.task ? "#" + root.message.task : ""
            tip: "Open the task"; tipAlign: "left"
            onClicked: root.press("task")
        }
        AppButton {
            readonly property int made: root.message && root.message.made || 0
            c: root.c; glyph: made ? "square-check" : "list-plus"; label: made ? "Made #" + made : "Make a task"
            tip: made ? "Open the task made from it" : "A task in Tasks with its title, its text as the note and its pictures attached"
            keys: "⇧T"; tipAlign: "left"
            onClicked: root.press(made ? "made" : "make")
        }
    }
}
