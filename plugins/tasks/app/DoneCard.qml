import QtQuick
import qs
import qs.kit

// "✅ Valmis: #N", the line a Claude session ends a finished turn with (the user's CLAUDE.md), as a card of its own at the
// end of the reply (MessageText, #4091): a circle-check in the theme's colour instead of the emoji, the task's number
// and its title, a click opens the task. The words alone were easy to miss at the end of a long reply, and the number
// told nothing of which task it was. It says Ready to review, as the task's status does after Claude's tasks_done, with the same
// ringed check as StatusMark's: Done is the user's own step after it, and the card shouldn't read as that (Jari).
// In the task's own thread (own) it names the page it is on: only Ready to review · #N, a lower card that opens nothing (the
// title is the page's heading, and a click would open the same page). As wide as the reply, as a code block. A plan's
// says Plan ready · #N (#4121).
Rectangle {
    id: card
    required property var c
    property int number: 0
    property var tasks: []             // the window's tasks, for the title (none found: the number alone)
    property int own: 0                // the thread's own task, if it is a task's
    signal open(int n)

    readonly property bool self: number === own
    readonly property bool hot: !self && hover.hovered
    readonly property var found: tasks.find(t => t.number === number) || null
    readonly property var task: self ? null : found
    // A plan (#4121): Claude's done on a task with tasks inside is its plan, for the user's Accept plan
    readonly property bool plan: !!found && (!!found.plan_ready || !!found.accepted)
    implicitHeight: self ? 44 : 58
    radius: 12
    // Under the pointer a stronger shade of its tint, as NumberChip's, so it reads as the thing to click
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hot ? 0.18 : 0.09)
    border.width: 1
    border.color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hot ? 0.45 : 0.25)
    Behavior on color { ColorAnimation { duration: 90 } }

    Text {
        id: icon
        x: 16
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g("circle-check")
        font.family: Icons.familyMedium; font.pixelSize: card.self ? 20 : 24
        color: card.c.primary
    }
    Column {
        anchors.left: icon.right; anchors.leftMargin: 14
        anchors.right: card.self ? parent.right : arrow.left; anchors.rightMargin: card.self ? 16 : 12
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            id: head
            width: parent.width
            text: (card.plan ? "Plan ready · #" : "Ready to review · #") + card.number
            elide: Text.ElideRight
            font.family: card.c.font; font.pixelSize: card.self ? Theme.size.text : Theme.size.small
            font.weight: Theme.weight.medium
            color: card.c.accent
        }
        Text {
            width: parent.width
            visible: text !== ""
            text: card.task ? card.task.title || "" : ""
            elide: Text.ElideRight
            font.family: card.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.medium
            color: card.c.title
        }
    }
    Text {
        id: arrow
        visible: !card.self
        anchors.right: parent.right; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g("chevron-right")
        font.family: Icons.familyLight; font.pixelSize: 16
        color: card.hot ? card.c.title : card.c.faint
    }
    HoverHandler { id: hover; enabled: !card.self; cursorShape: Qt.PointingHandCursor }
    TapHandler {
        enabled: !card.self
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: card.open(card.number)
    }
    Tip {
        x: 0; y: parent.height + 8
        c: card.c; text: "Open #" + card.number
        hovered: card.hot
    }
}
