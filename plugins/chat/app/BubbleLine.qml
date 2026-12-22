import QtQuick
import qs
import qs.kit

// A message in a conversation with one person as a phone's messages show it (#5147): the user's on the right in the
// theme's colour, the other one's on the left, a run's bubbles close together, the time only after a quiet half hour
// (Lines.js' pause), centred over them as a phone has it.
Item {
    id: root
    required property QtObject c
    required property var line
    property var linkMenu: null
    // The two sides are the column's edges, ConversationView's (colLeft, colSpan, #5211), these the narrow defaults: in a
    // wide pane the pane's, the user's at the right and the other's at the left (#5273). A bubble keeps a readable width
    // (textMax, ConversationView's bubbleMax, in characters), never the window's as macOS's Messages lets it (Jari)
    property real side: 26
    property real end: width - 26
    property real textMax: 492
    readonly property real most: Math.min(textMax + 28, (end - side) * 0.75)
    implicitHeight: (stamp.visible ? stamp.height + 14 : 0) + bubble.height + (line.last ? 10 : 3)

    Text {
        id: stamp
        visible: root.line.pause
        x: root.side + (root.end - root.side - width) / 2
        y: 8
        textFormat: Text.PlainText
        text: Regional.format(new Date(root.line.time), "time")   // a Date: Dates.js reads an ISO text as local time
        font.family: root.c.font; font.pixelSize: Theme.size.caption
        color: root.c.faint
    }
    // The text's own width up to most: a short message is a small bubble
    Text {
        id: measure
        visible: false
        textFormat: Text.PlainText      // others' lines: a tag is text, never a picture fetched
        text: body.content
        font: body.font
    }
    FontMetrics { id: tail; font: body.font }
    Rectangle {
        id: bubble
        y: stamp.visible ? stamp.height + 14 : 0
        width: Math.min(measure.implicitWidth, root.most - 28) + 28
        // lineHeight's room is put under each line, the last one's too: without it, as much over the text as under it (Jari, #5202)
        height: body.implicitHeight - tail.height * (body.lineHeight - 1) + 16
        x: root.line.mine ? root.end - width : root.side
        radius: 17
        color: root.line.mine ? root.c.ownBubble : root.c.raised   // as in Claude's threads (#5666)
        AppText {
            id: body
            x: 14; y: 8
            width: parent.width - 28
            c: root.c
            content: root.line.kind === "action" ? root.line.from + " " + root.line.text : root.line.text
            links: true
            // On the user's own, the theme's colour is link on tint of the same: the text's own colour, underlined (#5666)
            linkColor: root.line.mine ? root.c.title : null
            linkMenu: root.linkMenu
            lineHeight: 1.25
            font.pixelSize: Theme.size.text
            font.italic: root.line.kind === "action"
            color: root.line.mine ? root.c.title : root.c.body
            onLinkActivated: link => Qt.openUrlExternally(link)
        }
    }
}
