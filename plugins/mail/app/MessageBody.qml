import QtQuick
import qs
import qs.kit
import "kit/LineHeight.js" as LineHeight

// A message's text in the thread (Thread.qml): as text, or as HTML on the dark page or on light paper as sent (senders
// pick their colours for a white page). Its quoted history (quotes.js, found by Notmuch.qml as textCut and htmlCut)
// folds behind one row under its own text, which opens it in place, and closes it again (#5359): a reply from
// Outlook carries every earlier message of the thread under its few lines.
Column {
    id: body
    required property QtObject c
    required property var app
    required property var thread        // Thread.qml: the view mode, the open quotes, selection, links
    required property var msg
    readonly property bool asHtml: thread.htmlMode > 0 && msg.html !== ""
    readonly property bool paper: thread.htmlMode === 2
    readonly property var cut: asHtml ? msg.htmlCut : msg.textCut
    readonly property bool open: !!thread.quotesShown[msg.id]
    spacing: 0

    // The text view's text, or the HTML: own part first, then (opened) the quote. Without a cut, the whole message.
    function html(s) { return LineHeight.whole(paper ? s : thread.nm.darken(s, c.accent), LineHeight.READ) }
    function text(s) { return LineHeight.whole(app.rich(s), LineHeight.READ) }
    function part(s) { return s === "" ? "" : asHtml ? html(s) : text(s) }

    Rectangle {
        width: parent.width
        height: column.implicitHeight + (body.asHtml && body.paper ? 48 : 0)
        radius: 10
        color: body.asHtml && body.paper ? body.thread.paperBg : "transparent"
        Column {
            id: column
            x: body.asHtml && body.paper ? 24 : 0; y: x
            width: parent.width - 2 * x
            spacing: 14
            // Not read at all while folded: a long thread's tiles would each darken their HTML (#5359's review)
            BodyText { m: body; width: column.width; text: !body.visible ? "" : body.part(body.cut ? body.cut.own : body.asHtml ? body.msg.html : body.msg.body) }
            // The folded history: a small row, opened and closed by a click, or `.` for the whole thread (Thread.toggleQuotes)
            Rectangle {
                visible: body.cut !== null
                implicitWidth: row.implicitWidth + 24; implicitHeight: 26
                radius: 8
                color: quoteHover.hovered ? c.hover : "transparent"
                border.color: body.asHtml && body.paper ? Qt.rgba(0, 0, 0, 0.15) : c.line
                HoverHandler { id: quoteHover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: body.thread.showQuote(body.msg, !body.open) }
                Row {
                    id: row
                    anchors.centerIn: parent
                    spacing: 8
                    Text { text: "•••"; color: c.dim; font.family: c.font; font.pixelSize: Theme.size.caption; anchors.verticalCenter: parent.verticalCenter }
                    Text {
                        text: body.open ? "Hide earlier messages" : "Show earlier messages"
                        color: body.asHtml && body.paper ? body.thread.paperText : c.dim
                        font.family: c.font; font.pixelSize: Theme.size.small
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }
            BodyText { m: body; width: column.width; visible: body.cut !== null && body.open; text: visible ? body.part(body.cut.quote) : "" }
        }
    }

    // Inline: it sees no id of the file, so the message's body comes as m
    component BodyText: TextEdit {
        id: te
        required property var m
        readonly property bool paper: m.asHtml && m.paper
        readOnly: true
        selectByMouse: true
        activeFocusOnPress: false
        persistentSelection: true
        onSelectedTextChanged: m.thread.selected(this)
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.RichText
        // The HTML in the sender's fonts, as before (#4344)
        font.family: m.asHtml ? Qt.application.font.family : m.c.font
        font.pixelSize: Theme.size.text
        color: paper ? m.thread.paperText : m.c.body
        selectionColor: paper ? m.thread.paperSelection : m.c.textSel
        selectedTextColor: paper ? m.thread.paperText : m.c.textSelText
        onLinkActivated: link => m.thread.openLink(link)
        HoverHandler { id: hover; cursorShape: te.hoveredLink ? Qt.PointingHandCursor : Qt.IBeamCursor }
        TapHandler { acceptedButtons: Qt.RightButton; onTapped: point => te.m.thread.linkAt(te, point.position, te.m.msg) }
        LinkTip { c: te.m.c; view: te; pointer: hover }
    }
}
