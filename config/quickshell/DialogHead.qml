import QtQuick

// A dialog card's head: a glyph as tall as the two lines beside it, the title and a line under it (ClaudeConfirm,
// ClaudeWrite, CodeDialog).
Row {
    id: head
    property string glyph: ""
    property color tint: Theme.accent
    property string title: ""
    property string line: ""
    property string lineEnd: ""         // after the line, kept when it is cut: a closing quote
    property bool wraps: false          // the line on as many rows as it takes, instead of cut
    property int lineSize: Theme.size.caption

    spacing: 10
    Text {
        id: icon
        width: 36
        anchors.verticalCenter: parent.verticalCenter
        horizontalAlignment: Text.AlignHCenter
        text: Icons.g(head.glyph)
        color: head.tint
        font { family: Icons.familyThin; pixelSize: 30 }   // the thin stroke: at this size the regular one is heavy
    }
    Column {
        anchors.verticalCenter: parent.verticalCenter
        width: head.width - icon.width - head.spacing
        spacing: 2
        // Plain text, both: they may hold a name a device gave itself, or what was selected
        Text {
            width: parent.width
            text: head.title
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            color: Theme.title
            // A dialog's title: lead and demibold, as Inter's bold read heavy beside the rows (#4917)
            font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.demibold }
        }
        Row {
            width: parent.width
            Text {
                width: head.lineEnd ? Math.min(implicitWidth, parent.width - end.width) : parent.width
                text: head.line
                textFormat: Text.PlainText
                wrapMode: head.wraps ? Text.Wrap : Text.NoWrap
                elide: head.wraps ? Text.ElideNone : Text.ElideRight
                color: Theme.dim
                font { family: Theme.font; pixelSize: head.lineSize }
            }
            Text {
                id: end
                text: head.lineEnd
                color: Theme.dim
                font { family: Theme.font; pixelSize: head.lineSize }
            }
        }
    }
}
