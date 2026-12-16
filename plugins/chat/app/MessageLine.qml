import QtQuick
import qs
import qs.kit
import "Nick.js" as Nick

// A message as a channel shows it (#5147), and a conversation with one person "like a channel", in the way of a social
// feed's posts (Threads, Jari's pick): a run starts with a round mark of the person (their initials in their colour:
// IRC has no pictures), their name bold and how long ago faint on one line, the text under it, and room (no
// line, Jari #5206) between one person's run and the next. The rest of a run follows under the same name as paragraphs. In a wide pane
// the column spans the pane from under the header's name (ConversationView's colLeft, #5211, #5273), its text to
// the left and wrapped at a readable width (textMax). A line naming the user is tinted across the row; an action (/me) is one quiet line in italics. A click on
// the name or the mark: that person's menu; a right click anywhere on the line too (#5205), but on a link, whose own menu it is.
Item {
    id: root
    required property QtObject c
    required property var line
    property var linkMenu: null
    property bool named: false            // it names the user
    signal nickClicked(Item anchor, string nick)
    property real textMax: 670            // the text's widest, ConversationView's lineMax: long lines are hard to read
    // The column's left and right edges, ConversationView's (colLeft, colSpan): set by it, these the narrow defaults
    property real side: 26
    property real end: width - 26
    readonly property int mark: 36
    readonly property real textX: side + mark + 14
    readonly property bool action: line.kind === "action"
    // 28 px between runs (12 after the last + 16 before the next head), 34 before (Jari, #5206)
    implicitHeight: col.y + col.implicitHeight + (line.last ? 12 : 4)

    TapHandler {
        acceptedButtons: Qt.RightButton
        enabled: !root.line.mine && !!root.line.from
        onTapped: point => {
            const at = body.mapFromItem(root, point.position.x, point.position.y)
            if (body.linkAt(at.x, at.y)) return
            root.nickClicked(root.line.head && !root.action ? nick : body, root.line.from)
        }
    }

    // A line naming the user: a soft tint across the whole row, its mark and name included, from edge to edge of the
    // column and with no bar (Jari, #5228). Lines of one run that name the user in a row join into one tint
    property bool joinUp: false           // the line before, in this run, names the user too
    property bool joinDown: false         // and the one after
    Rectangle {
        visible: root.named
        x: root.side - 10
        width: root.end - root.side + 20
        y: root.joinUp || !root.line.head ? 0 : col.y - 10
        height: (root.joinDown || !root.line.last ? root.height : col.y + col.implicitHeight + 8) - y
        topLeftRadius: root.joinUp ? 0 : 10; topRightRadius: topLeftRadius
        bottomLeftRadius: root.joinDown ? 0 : 10; bottomRightRadius: bottomLeftRadius
        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.10)
    }
    // The person's mark: their initials in their colour
    Rectangle {
        id: avatar
        visible: root.line.head && !root.action
        x: root.side; y: col.y + 1
        width: root.mark; height: root.mark; radius: root.mark / 2
        color: root.line.mine ? root.c.raised : Nick.color(root.line.from)
        Text {
            anchors.centerIn: parent
            textFormat: Text.PlainText
            // Two letters, as one mixed people up (Nick.js: JamesCalligeros[m] → JC, jvoisin → JV, #5206)
            text: Nick.initials(root.line.from)
            // A size down from one letter's (large): two fit the round mark with room around them
            font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            color: root.line.mine ? root.c.title : root.c.solid
        }
        HoverHandler { cursorShape: root.line.mine ? Qt.ArrowCursor : Qt.PointingHandCursor }
        TapHandler { onTapped: root.nickClicked(avatar, root.line.from) }
    }
    Column {
        id: col
        x: root.textX
        y: root.line.head ? 16 : 6
        width: Math.min(root.end - x, root.textMax)
        spacing: 4
        Row {
            visible: root.line.head && !root.action
            spacing: 8
            Text {
                id: nick
                textFormat: Text.PlainText
                text: root.line.from
                // The text's size, set apart by its weight (Jari, #5206)
                font.family: root.c.font; font.pixelSize: Theme.size.text; font.weight: Theme.weight.demibold
                color: root.c.title
                HoverHandler { cursorShape: root.line.mine ? Qt.ArrowCursor : Qt.PointingHandCursor }
                TapHandler { onTapped: root.nickClicked(nick, root.line.from) }
            }
            Text {
                anchors.baseline: nick.baseline
                textFormat: Text.PlainText
                text: Regional.age(new Date(root.line.time))   // a Date: Dates.js reads an ISO text as local time, its Z unheeded
                font.family: root.c.font; font.pixelSize: Theme.size.body
                color: root.c.faint
            }
        }
        AppText {
            id: body
            width: parent.width
            c: root.c
            content: root.action ? root.line.from + " " + root.line.text : root.line.text
            links: true
            linkMenu: root.linkMenu
            // As big as a Claude conversation's text (ClaudeReply: Theme.size.text, 1.3), so the desk's threads read
            // alike (Jari, #5206)
            lineHeight: 1.3
            font.pixelSize: Theme.size.text
            font.italic: root.action
            color: root.action ? root.c.dim : root.c.body
            onLinkActivated: link => Qt.openUrlExternally(link)
        }
    }
}
