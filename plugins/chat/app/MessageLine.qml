import QtQuick
import qs
import qs.kit
import "Nick.js" as Nick

// A message as a channel shows it (#5147), and a conversation with one person "like a channel", in the way of a social
// feed's posts (Threads, Jari's pick): a run starts with a round mark of the person (their initial in their colour:
// IRC has no pictures), their name bold and how long ago faint on one line, the text under it, and a thin line
// between one person's run and the next. The rest of a run follows under the same name as paragraphs. In a wide pane
// the column stays a readable width, centred, its text to the left. A line naming the user is tinted, with a bar in the
// theme's colour; an action (/me) is one quiet line in italics. A click on the name or the mark: that person's menu;
// a right click anywhere on the line too (#5205), but on a link, whose own menu it is.
Item {
    id: root
    required property QtObject c
    required property var line
    property var linkMenu: null
    property bool named: false            // it names the user
    signal nickClicked(Item anchor, string nick)
    readonly property real column: 720    // the whole post's widest: long lines are hard to read
    readonly property real side: Math.max(26, (width - column) / 2)
    readonly property int mark: 36
    readonly property real textX: side + mark + 14
    readonly property bool action: line.kind === "action"
    implicitHeight: col.y + col.implicitHeight + (line.last ? 16 : 4)

    TapHandler {
        acceptedButtons: Qt.RightButton
        enabled: !root.line.mine && !!root.line.from
        onTapped: point => {
            const at = body.mapFromItem(root, point.position.x, point.position.y)
            if (body.linkAt(at.x, at.y)) return
            root.nickClicked(root.line.head && !root.action ? nick : body, root.line.from)
        }
    }

    // Between runs: a post's line, where another post came just before (Lines.js' top)
    Rectangle {
        visible: root.line.head && !!root.line.top
        x: root.side; width: Math.min(root.width - 2 * root.side, root.column); height: 1
        color: root.c.divider
    }
    Rectangle {
        visible: root.named
        x: root.textX - 12; y: col.y - 4
        width: Math.min(root.width - x - root.side + 12, root.column - root.mark + 10); height: col.implicitHeight + 8
        radius: 8
        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.10)
        Rectangle { width: 3; height: parent.height; radius: 1.5; color: root.c.primary }
    }
    // The person's mark: their initial in their colour
    Rectangle {
        id: avatar
        visible: root.line.head && !root.action
        x: root.side; y: col.y + 1
        width: root.mark; height: root.mark; radius: root.mark / 2
        color: root.line.mine ? root.c.raised : Nick.color(root.line.from)
        Text {
            anchors.centerIn: parent
            textFormat: Text.PlainText
            // IRC's own characters (_ [ ] ^ | …) skipped; a nickname of only those keeps its first, and Ä stays Ä
            text: (root.line.from.replace(/^[_\-\[\]\\^{}|`]+/, "").charAt(0) || root.line.from.charAt(0)).toUpperCase()
            font.family: root.c.font; font.pixelSize: Theme.size.large; font.weight: Theme.weight.demibold
            color: root.line.mine ? root.c.title : root.c.solid
        }
        HoverHandler { cursorShape: root.line.mine ? Qt.ArrowCursor : Qt.PointingHandCursor }
        TapHandler { onTapped: root.nickClicked(avatar, root.line.from) }
    }
    Column {
        id: col
        x: root.textX
        y: root.line.head ? 18 : 6
        width: Math.min(root.width - x - root.side, root.column - root.mark - 14)
        spacing: 4
        Row {
            visible: root.line.head && !root.action
            spacing: 8
            Text {
                id: nick
                textFormat: Text.PlainText
                text: root.line.from
                font.family: root.c.font; font.pixelSize: Theme.size.lead; font.weight: Theme.weight.demibold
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
