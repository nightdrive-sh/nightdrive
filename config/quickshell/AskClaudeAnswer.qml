import QtQuick
import "AskClaudeMarkdown.js" as Md

// Claude's own words in Ask Claude's conversation (AskClaudeThread), as formatted Markdown; an error in the same place
// as plain text. While it comes in word by word (#5487), the thread's AskClaudeRevealer gives its HTML (revealed).
// Links open in the browser, the web's alone (#5398), and a right click on one has the thread's link menu.
Item {
    id: a
    required property Item thread
    property string text: ""
    property bool markdown: true    // an error is plain text
    property bool live: false       // still being written: its half-done last line is made whole (AskClaudeMarkdown.js)
    property bool revealing: false  // its words are coming in one by one: revealed is its HTML so far
    property string revealed: ""
    property color color: Theme.text
    property int fontSize: 15
    implicitHeight: body.implicitHeight
    AskClaudeSaid {
        id: body
        thread: a.thread
        width: a.width
        textFormat: a.markdown ? TextEdit.RichText : TextEdit.PlainText
        text: !a.markdown ? a.text : a.revealing ? a.revealed : Md.html(a.text, Theme, a.fontSize, a.live)
        color: a.color
        font.pixelSize: a.fontSize
        onLinkActivated: link => a.thread.openLink(link)
        HoverHandler { cursorShape: body.hoveredLink !== "" ? Qt.PointingHandCursor : Qt.IBeamCursor }
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: point => a.thread.linkMenuAt(body, point.position)
        }
    }
}
