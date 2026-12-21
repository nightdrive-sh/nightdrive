import QtQuick
import "AskClaudeMarkdown.js" as Md

// Claude's own words in Ask Claude's conversation (AskClaudeThread), as formatted Markdown; an error in the same place
// as plain text. While it comes in a line at a time (#5579), the thread's AskClaudeRevealer gives its HTML: the lines
// already in (before) in the text itself, and over it a copy with the coming ones (html), shown only below them,
// fading and rising into place by progress. When they are in, the text takes them and the copy hides, at the same place.
// bot: Claude's robot beside its first line (#5579), the turn's last answer's: it stays here from the moment the answer
// begins, where it was while Claude worked (AskClaudeWorking), so it doesn't move as the text comes or the turn ends.
// Links open in the browser, the web's alone (#5398), and a right click on one has the thread's link menu.
Item {
    id: a
    required property Item thread
    property string text: ""
    property bool markdown: true    // an error is plain text
    property bool live: false       // still being written: its half-done last line is made whole (AskClaudeMarkdown.js)
    property bool revealing: false  // its lines are coming in: reveal (AskClaudeRevealer) has its HTML so far
    property var reveal: null
    property color color: Theme.text
    property int fontSize: 15
    property bool bot: false        // the robot beside it, in the column left of it
    property bool botRunning: false
    property string botMood: "look"
    property string waiting: ""     // said beside the robot while none of the text is in yet (its first line is written)

    // --- Tunables ---
    readonly property int rise: 6           // how far a coming line rises into place
    readonly property int botSize: 22       // AskClaudeTurnTop's and AskClaudeWorking's
    readonly property int botGap: 12

    readonly property bool coming: revealing && reveal !== null && reveal.progress < 1
    implicitHeight: a.coming ? Math.max(body.implicitHeight, over.implicitHeight) : body.implicitHeight

    AskClaudeSaid {
        id: body
        thread: a.thread
        width: a.width
        textFormat: a.markdown ? TextEdit.RichText : TextEdit.PlainText
        text: !a.markdown ? a.text : a.revealing ? (a.coming ? a.reveal.before : a.reveal.html) : Md.html(a.text, Theme, a.fontSize, a.live)
        color: a.color
        font.pixelSize: a.fontSize
        onLinkActivated: link => a.thread.openLink(link)
        HoverHandler { cursorShape: body.hoveredLink !== "" ? Qt.PointingHandCursor : Qt.IBeamCursor }
        TapHandler {
            acceptedButtons: Qt.RightButton
            onTapped: point => a.thread.linkMenuAt(body, point.position)
        }
    }
    // The coming lines: the whole text so far, shown only below the lines already in (the body draws those)
    Item {
        id: coming
        visible: a.coming
        // Where the coming lines begin: under the text already in, or the first new line's top when it continues the
        // text's last block (a code fence's next line, whose block ready() closed before)
        readonly property real from: !visible || a.reveal.before === "" || over.text === "" ? 0
            : Math.min(body.implicitHeight, over.positionToRectangle(body.length + 1).y)
        y: from
        width: a.width
        height: Math.max(0, over.implicitHeight - from) + a.rise
        clip: true
        opacity: a.coming ? a.reveal.progress : 0
        AskClaudeSaid {
            id: over
            thread: a.thread
            enabled: false          // a picture of the text: the body below is the one to select
            width: a.width
            y: -coming.from + (a.coming ? (1 - a.reveal.progress) * a.rise : 0)
            textFormat: TextEdit.RichText
            text: a.coming ? a.reveal.html : ""
            color: a.color
            font.pixelSize: a.fontSize
        }
    }
    // Until its first line is in, what Claude does, as the working row said before the answer took its robot (review)
    Text {
        visible: a.revealing && a.reveal !== null && a.reveal.html === "" && a.waiting !== ""
        y: Math.round(1 + (a.botSize - height) / 2)
        textFormat: Text.PlainText
        text: a.waiting
        color: Theme.dim
        font { family: Theme.font; pixelSize: a.fontSize - 2 }
    }
    AskClaudeGlyph {
        visible: a.bot
        x: -a.botSize - a.botGap
        y: 1
        size: a.botSize
        color: Theme.accent
        running: a.botRunning
        mood: a.botMood
    }
}
