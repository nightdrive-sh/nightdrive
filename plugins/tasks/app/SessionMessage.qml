import QtQuick
import qs
import qs.kit

// Another Claude session's message in a thread (#3938): a task's session reporting to the PM, a PM to a task, one
// session to another (lib/handoff.py sender). The transcript gives it as the user's, so it read as yours; here it has
// a heading of its own (the bot's icon, who sent it, its task's #N chip, which opens the task) and a quiet card with a
// line down its left edge, never your bubble. The line before it that tells Claude how to answer is not shown
// (transcript.said_line): Claude still has it.
// Folded to one line by default (#4415): with many runs reporting, their whole reports (often 10+ lines) filled the
// thread, though they are there only to say "this was sent" and the reply after one says what matters. Folded, the
// head line carries the text's first line, cut; a click (or Return/Space with the keys on it) opens it whole, a click
// on its head folds it again.
Rectangle {
    id: card
    required property var c
    property var from: ({})            // {kind: task|pm|session, task, title, project, name}
    property string text: ""
    property var linkMenu: null        // the thread's AppLinkMenu, for a right click on a link
    property var refs: null            // the thread's #N pattern (Thread.refs, #4148)
    property var tasks: []             // the window's tasks, for a done card's title (MessageText, #4091)
    property int own: 0                // the thread's own task
    // Where the opened ones are kept (Thread.qml: fromOpen, toggleFrom): the ListView drops a row out of sight and
    // makes it again, which would fold it back. Without one the card keeps its own.
    property var keep: null
    signal openNumber(int n)

    readonly property string who: from.kind === "task" ? "Message from session"
                                : from.kind === "pm" ? "Message from " + (from.project || "the project") + "'s Project Manager"
                                : from.name ? "Message from session “" + from.name + "”"
                                : "Message from another session"
    // Which message this is, for keep: who sent it and how it begins (a thread has no ids for its lines)
    readonly property string key: (from.kind || "") + (from.task || "") + "|" + text.slice(0, 200)
    property bool ownOpen: false
    readonly property bool open: keep ? !!keep.fromOpen[key] : ownOpen
    function toggle() { if (keep) keep.toggleFrom(key); else ownOpen = !ownOpen }

    // The text's first line as plain words: the Markdown marks a line may start with or hold are left out
    readonly property string firstLine: {
        const line = (text.split("\n").find(l => l.trim()) || "").trim()
        return line.replace(/^(#{1,6}\s+|[-*+>]\s+|\d+[.)]\s+)/, "")
                   .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
                   .replace(/(\*\*|__|`)/g, "")
    }

    implicitHeight: open ? body.y + body.implicitHeight + 14 : head.y + head.height + 11
    radius: 10
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered && !open ? 0.1 : 0.06)
    border.width: activeFocus ? 1 : 0
    border.color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, 0.6)
    clip: true

    activeFocusOnTab: true
    Keys.onPressed: e => {
        if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) { card.toggle(); e.accepted = true }
    }

    // Folded, the whole card opens it; open, only its head folds it, so the text can be selected and its links clicked
    HoverHandler { id: hover; cursorShape: !card.open || point.position.y < body.y ? Qt.PointingHandCursor : Qt.ArrowCursor }
    TapHandler {
        onTapped: (point) => { if (!card.open || point.position.y < body.y - 4) card.toggle() }
    }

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
        width: parent.width - 30 - fold.width - 8
        spacing: 8
        // What the glyph, who and the chip leave for the title and, folded, the first line
        readonly property real rest: Math.max(0, width - title.x)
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
        // The task's title, short: the chip says which, this what it is about. Folded, it leaves the first line at
        // least half of the room
        Text {
            id: title
            anchors.verticalCenter: parent.verticalCenter
            width: card.open ? head.rest : Math.min(implicitWidth, head.rest * 0.4)
            visible: !!card.from.title
            text: card.from.title || ""
            elide: Text.ElideRight
            font.family: card.c.font; font.pixelSize: Theme.size.body
            color: card.c.faint
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: !card.open && text !== ""
            width: Math.max(0, head.rest - (title.visible ? title.width + head.spacing : 0))
            text: card.firstLine
            elide: Text.ElideRight
            maximumLineCount: 1
            textFormat: Text.PlainText
            font.family: card.c.font; font.pixelSize: Theme.size.body
            color: card.c.text
        }
    }
    // Which way a click goes: down to open, up to fold
    Text {
        id: fold
        anchors.right: parent.right; anchors.rightMargin: 14
        anchors.verticalCenter: head.verticalCenter
        text: Icons.g(card.open ? "chevron-up" : "chevron-down")
        font.family: Icons.familyMedium; font.pixelSize: 14
        color: hover.hovered ? card.c.dim : card.c.faint
    }

    // Written by a Claude, so Markdown, as Claude's replies are
    MessageText {
        id: body
        x: 16; y: head.y + head.height + 8
        width: parent.width - 30
        visible: card.open
        c: card.c
        linkMenu: card.linkMenu
        refs: card.refs
        tasks: card.tasks
        own: card.own
        onOpenNumber: n => card.openNumber(n)
        text: card.text
    }
}
