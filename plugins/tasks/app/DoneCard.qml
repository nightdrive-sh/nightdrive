import QtQuick
import qs
import qs.kit

// "✅ Valmis: #N", the line a Claude session ends a finished turn with (the user's CLAUDE.md), as a card of its own at the
// end of the reply (MessageText, #4091): a circle-check in the theme's colour instead of the emoji, the task's number
// and its title, a click opens the task. The words alone were easy to miss at the end of a long reply, and the number
// told nothing of which task it was.
Rectangle {
    id: card
    required property var c
    property int number: 0
    property var tasks: []             // the window's tasks, for the title (none found: the number alone)
    signal open(int n)

    readonly property var task: tasks.find(t => t.number === number) || null
    implicitWidth: 560
    implicitHeight: 58
    radius: 12
    // Under the pointer a stronger shade of its tint, as NumberChip's, so it reads as the thing to click
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered ? 0.18 : 0.09)
    border.width: 1
    border.color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered ? 0.45 : 0.25)
    Behavior on color { ColorAnimation { duration: 90 } }

    Text {
        id: icon
        x: 16
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g("circle-check")
        font.family: Icons.familyMedium; font.pixelSize: 24
        color: card.c.primary
    }
    Column {
        anchors.left: icon.right; anchors.leftMargin: 14
        anchors.right: arrow.left; anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Text {
            width: parent.width
            text: "Done · #" + card.number
            elide: Text.ElideRight
            font.family: card.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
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
        anchors.right: parent.right; anchors.rightMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        text: Icons.g("chevron-right")
        font.family: Icons.familyLight; font.pixelSize: 16
        color: hover.hovered ? card.c.title : card.c.faint
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler {
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: card.open(card.number)
    }
    Tip {
        x: 0; y: parent.height + 8
        c: card.c; text: "Open #" + card.number
        hovered: hover.hovered
    }
}
