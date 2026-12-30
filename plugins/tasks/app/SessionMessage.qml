import QtQuick
import qs
import qs.kit

// Another Claude session's message in a thread (#3938): a task's session reporting to the PM, a PM to a task, one
// session to another (lib/handoff.py sender). The transcript gives it as the user's, so it read as yours; here it has
// a heading of its own (the bot's icon, who sent it, its task's #N chip, which opens the task) and a quiet card,
// never your bubble (its tint and heading set it apart; its left edge's line went in #4442). The line before it that tells Claude how to answer is not shown
// (transcript.said_line): Claude still has it.
// Folded to one line by default (#4415): with many runs reporting, their whole reports (often 10+ lines) filled the
// thread, though they are there only to say "this was sent" and the reply after one says what matters. Folded, the
// head line is only who sent it and the task's title: the text's first line beside them made it too full (#4495).
// A click (or Return/Space with the keys on it) opens it whole, a click on its head folds it again.
// A run's first prompt (from.kind "prompt", transcript.said_line, #5383) is such a tile too: Do task (or Create plan),
// the task's #N and title, and the beginning of its note under them; the long instructions every run gets are in it
// only opened. What the run was sent stays the same (prompts.py): only the thread shows it so.
Rectangle {
    id: card
    required property var c
    property var from: ({})            // {kind: task|pm|session|prompt, task, title, project, name, verb, note}
    property string text: ""
    property var linkMenu: null        // the thread's AppLinkMenu, for a right click on a link
    property var refs: null            // the thread's #N pattern (Thread.refs, #4148)
    property var refDone: null         // and which of them are done (Thread.refDone, #6369)
    property bool refPills: false
    property var tasks: []             // the window's tasks, for a done card's title (MessageText, #4091)
    property int own: 0                // the thread's own task
    // Where the opened ones are kept (Thread.qml: fromOpen, toggleFrom): the ListView drops a row out of sight and
    // makes it again, which would fold it back. Without one the card keeps its own.
    property var keep: null
    signal openNumber(int n)

    readonly property bool prompt: from.kind === "prompt"
    readonly property string who: prompt ? (from.verb === "Plan" ? "Create plan" : "Do task")
                                : from.kind === "task" ? "Message from session"
                                : from.kind === "pm" ? "Message from " + (from.project || "the project") + "'s Project Manager"
                                : from.name ? "Message from session “" + from.name + "”"
                                : "Message from another session"
    // Which message this is, for keep: who sent it and how it begins (a thread has no ids for its lines)
    readonly property string key: (from.kind || "") + (from.task || "") + "|" + text.slice(0, 200)
    property bool ownOpen: false
    readonly property bool open: keep ? !!keep.fromOpen[key] : ownOpen
    function toggle() { if (keep) keep.toggleFrom(key); else ownOpen = !ownOpen }

    implicitHeight: open ? body.y + body.implicitHeight + 14
                  : preview.visible ? preview.y + preview.height + 12 : head.y + head.height + 11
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

    Row {
        id: head
        x: 16; y: 11
        width: parent.width - 30 - fold.width - 8
        spacing: 8
        // What the glyph, who and the chip leave for the title
        readonly property real rest: Math.max(0, width - title.x)
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(card.prompt ? (card.from.verb === "Plan" ? "lightbulb" : "play") : "bot")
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
            number: card.from.kind === "task" || card.prompt ? card.from.task || 0 : 0
            opens: number !== card.own       // the page's own task is open already
            onOpen: card.openNumber(number)
        }
        // The task's title: the chip says which, this what it is about
        Text {
            id: title
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, head.rest)
            visible: !!card.from.title
            text: card.from.title || ""
            elide: Text.ElideRight
            font.family: card.c.font; font.pixelSize: Theme.size.body
            color: card.c.faint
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

    // A prompt's note, folded: its first lines, which say what the task is; the rest is in the prompt opened
    Text {
        id: preview
        x: 16; y: head.y + head.height + 6
        width: parent.width - 30
        visible: card.prompt && !card.open && !!card.from.note
        text: (card.from.note || "").replace(/\n\s*\n/g, "\n")   // no blank line to spend a line on
        textFormat: Text.PlainText
        wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight
        // A little under the thread's other text (ClaudeReply, ClaudeSaid: 1.3), Jari's pick (#5650): #5637's 0.88 packed
        // the three lines too tight to read, 1.3 and 1.2 left them loose for a preview
        lineHeight: 1.1
        font.family: card.c.font; font.pixelSize: Theme.size.body
        color: card.c.dim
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
        refDone: card.refDone
        refPills: card.refPills
        tasks: card.tasks
        own: card.own
        onOpenNumber: n => card.openNumber(n)
        text: card.text
    }
}
