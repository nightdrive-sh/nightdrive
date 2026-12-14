import QtQuick
import qs
import qs.kit
import "Nick.js" as Nick

// A message as a channel shows it (#5147), and a conversation with one person "like a channel": the name and the time
// over the first of a run, the rest under it with no name. A line naming the user has a bar in the theme's colour at
// its left. An action (/me) is one quiet line in italics. A click on the name: what can be done with that person.
Item {
    id: root
    required property QtObject c
    required property var line
    property real most: 760              // the text's widest: long lines are hard to read
    property var linkMenu: null
    property bool named: false            // it names the user
    signal nickClicked(Item anchor, string nick)
    readonly property real gutter: 26
    implicitHeight: col.implicitHeight + (line.head ? 10 : 2) + (line.last ? 6 : 0)

    Rectangle {
        visible: root.named
        x: root.gutter - 12; y: col.y - 2
        width: Math.min(root.width - x - 8, root.most + 24); height: col.implicitHeight + 4
        radius: 6
        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.10)
        Rectangle { width: 3; height: parent.height; radius: 1.5; color: root.c.primary }
    }
    Column {
        id: col
        x: root.gutter
        y: root.line.head ? 10 : 2
        width: Math.min(root.width - x - 24, root.most)
        spacing: 3
        Row {
            visible: root.line.head && root.line.kind !== "action"
            spacing: 8
            Text {
                id: nick
                textFormat: Text.PlainText
                text: root.line.from
                font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
                color: root.line.mine ? root.c.title : Nick.color(root.line.from)
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.nickClicked(nick, root.line.from) }
            }
            Text {
                anchors.baseline: nick.baseline
                textFormat: Text.PlainText
                text: Regional.format(root.line.time, "time")
                font.family: root.c.font; font.pixelSize: Theme.size.caption
                color: root.c.faint
            }
        }
        AppText {
            width: parent.width
            c: root.c
            content: root.line.kind === "action" ? root.line.from + " " + root.line.text : root.line.text
            links: true
            linkMenu: root.linkMenu
            lineHeight: 1.3
            font.pixelSize: Theme.size.text
            font.italic: root.line.kind === "action"
            color: root.line.kind === "action" ? root.c.dim : root.c.body
            onLinkActivated: link => Qt.openUrlExternally(link)
        }
    }
}
