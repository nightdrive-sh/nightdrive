import QtQuick
import qs
import qs.kit

// Another Claude session's message in a thread (#3938): a task's session reporting to the PM, a PM to a task, one
// session to another (lib/handoff.py sender). The transcript gives it as the user's, so it read as yours; here it has
// a heading of its own (the bot's icon, who sent it, its task's #N chip, which opens the task) and a quiet card with a
// line down its left edge, never your bubble. The line before it that tells Claude how to answer is not shown
// (transcript.said_line): Claude still has it.
Rectangle {
    id: card
    required property var c
    property var from: ({})            // {kind: task|pm|session, task, title, project, name}
    property string text: ""
    property var linkMenu: null        // the thread's AppLinkMenu, for a right click on a link
    property var refs: null            // the thread's #N pattern (Thread.refs, #4148)
    property var tasks: []             // the window's tasks, for a done card's title (MessageText, #4091)
    property int own: 0                // the thread's own task
    signal openNumber(int n)

    readonly property string who: from.kind === "task" ? "Message from session"
                                : from.kind === "pm" ? "Message from " + (from.project || "the project") + "'s Project Manager"
                                : from.name ? "Message from session “" + from.name + "”"
                                : "Message from another session"
    implicitHeight: body.y + body.implicitHeight + 14
    radius: 10
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.06)

    // The line down its left edge: what sets it apart at a glance, as the bubble does yours
    Rectangle {
        width: 3; radius: 1.5
        anchors.top: parent.top; anchors.bottom: parent.bottom; anchors.margins: 8
        x: 0
        color: Qt.rgba(card.c.primary.r, card.c.primary.g, card.c.primary.b, 0.55)
    }

    Row {
        id: head
        x: 16; y: 11
        width: parent.width - 30
        spacing: 8
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("bot")
            font.family: Icons.familyMedium; font.pixelSize: 15
            color: card.c.accent
        }
        Text {
            id: label
            anchors.verticalCenter: parent.verticalCenter
            text: card.who
            font.family: card.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            color: card.c.dim
        }
        NumberChip {
            id: chip
            anchors.verticalCenter: parent.verticalCenter
            c: card.c
            number: card.from.kind === "task" ? card.from.task || 0 : 0
            opens: true
            onOpen: card.openNumber(number)
        }
        // The task's title, short: the chip says which, this what it is about
        Text {
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, head.width - x)
            visible: !!card.from.title
            text: card.from.title || ""
            elide: Text.ElideRight
            font.family: card.c.font; font.pixelSize: Theme.size.body
            color: card.c.faint
        }
    }

    // Written by a Claude, so Markdown, as Claude's replies are
    MessageText {
        id: body
        x: 16; y: head.y + head.height + 8
        width: parent.width - 30
        c: card.c
        linkMenu: card.linkMenu
        refs: card.refs
        tasks: card.tasks
        own: card.own
        onOpenNumber: n => card.openNumber(n)
        text: card.text
    }
}
