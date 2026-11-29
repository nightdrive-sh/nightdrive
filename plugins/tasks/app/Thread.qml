import QtQuick
import qs
import qs.kit

// The right side of a task's page: its Claude session's conversation (cli.py thread: your prompts, Claude's replies,
// its tool calls as one faint line each), the newest at the bottom, and a field under it. What you write goes to the
// session: typed into its window while it runs, else the session is resumed with it (work.say).
Rectangle {
    id: thread
    required property var c
    property var lines: []
    property string kind: ""          // Status.state's kind
    property bool hasSession: false
    signal send(string text)
    signal leave()                    // Esc in the field
    property var ask: null            // what the turn waits to be allowed (PermitCard)
    signal answered(bool allow, var chosen)   // chosen: a question's answers (PermitCard)
    function focusField() { field.forceActiveFocus() }

    radius: 14
    color: Qt.rgba(c.raised.r, c.raised.g, c.raised.b, 0.6)
    border.width: 1
    border.color: c.divider

    Text {
        id: head
        x: 22; y: 18
        text: "Claude"
        font.family: thread.c.font; font.pixelSize: 13; font.weight: Font.DemiBold
        color: thread.c.title
    }

    ListView {
        id: list
        anchors.top: head.bottom; anchors.topMargin: 12
        anchors.left: parent.left; anchors.right: parent.right
        anchors.bottom: permit.top; anchors.bottomMargin: 12
        anchors.leftMargin: 22; anchors.rightMargin: 22
        clip: true
        spacing: 14
        // As a chat: laid out from the bottom, the newest first in the model, so the newest is in sight and stays
        // there as lines come; scrolling up reads back
        verticalLayoutDirection: ListView.BottomToTop
        model: thread.lines.slice().reverse()
        boundsBehavior: Flickable.StopAtBounds
        // A conversation that fits doesn't scroll: laid out from the bottom, the touchpad's scroll would pull it to
        // the top and the view put it back, a jump each time
        interactive: contentHeight > height
        TouchScroll { view: list; enabled: list.contentHeight > list.height }
        delegate: Item {
            id: said
            required property var modelData
            readonly property bool mine: modelData.role === "user"
            readonly property bool tool: modelData.kind === "tool"
            width: list.width
            height: tool ? toolLine.implicitHeight : bubble.height
            Text {
                id: toolLine
                visible: said.tool
                width: parent.width
                text: "›  " + said.modelData.text
                elide: Text.ElideRight
                font.family: thread.c.mono; font.pixelSize: 12
                color: said.modelData.status === "error" || said.modelData.status === "denied" ? thread.c.danger : thread.c.faint
            }
            Rectangle {
                id: bubble
                visible: !said.tool
                anchors.right: said.mine ? parent.right : undefined
                width: said.mine ? Math.min(parent.width * 0.85, words.implicitWidth + 28) : parent.width
                // Yours: 10 above, 8 below (the line height leaves room under the text); Claude's: its MessageText
                height: said.mine ? words.implicitHeight + 18 : reply.implicitHeight + (pics.visible ? pics.height + 10 : 0)
                radius: 12
                color: said.mine ? Qt.rgba(thread.c.primary.r, thread.c.primary.g, thread.c.primary.b, 0.16) : "transparent"
                Text {
                    id: words
                    visible: said.mine
                    x: 14; y: 10
                    width: Math.min(implicitWidth, list.width * 0.85 - 28)
                    text: said.mine ? said.modelData.text : ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    lineHeight: 1.3
                    font.family: thread.c.font; font.pixelSize: 14
                    color: thread.c.body
                }
                MessageText {
                    id: reply
                    visible: !said.mine
                    width: parent.width
                    c: thread.c
                    text: said.mine ? "" : said.modelData.text
                }
                // The pictures a reply names (/tmp/… screenshots), shown big on a click (#3893)
                FileRefs {
                    id: pics
                    y: reply.implicitHeight + 10
                    width: parent.width
                    c: thread.c
                    text: said.mine || said.tool ? "" : said.modelData.text || ""
                }
            }
        }
    }
    Text {
        anchors.centerIn: list
        visible: thread.lines.length === 0
        width: list.width - 20
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        lineHeight: 1.35
        text: thread.hasSession ? "The session has said nothing yet."
            : "No session yet.\nCreate plan talks it through with you first; Do task starts the work."
        font.family: thread.c.font; font.pixelSize: 14
        color: thread.c.faint
    }

    PermitCard {
        id: permit
        c: thread.c
        ask: thread.ask
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: box.top
        anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.bottomMargin: visible ? 10 : 0
        onAnswered: (allow, chosen) => thread.answered(allow, chosen)
    }
    Rectangle {
        id: box
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 14
        height: Math.max(46, field.contentHeight + 26)
        radius: 12
        color: thread.c.solid
        border.width: 1
        border.color: field.activeFocus ? Qt.rgba(thread.c.primary.r, thread.c.primary.g, thread.c.primary.b, 0.6) : thread.c.divider
        // The whole box is the field's: a click anywhere in it puts the keys there, at the end of what is written
        // (the text itself is one line high, a small target)
        HoverHandler { cursorShape: Qt.IBeamCursor }
        TapHandler {
            onTapped: if (!field.activeFocus) { field.forceActiveFocus(); field.cursorPosition = field.length }
        }
        TextEdit {
            id: field
            anchors.left: parent.left; anchors.right: sendGlyph.left
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: 16; anchors.rightMargin: 10
            wrapMode: TextEdit.Wrap
            font.family: thread.c.font; font.pixelSize: 14
            color: thread.c.title
            selectionColor: thread.c.sel
            Text {
                visible: !field.text && !field.activeFocus
                text: thread.hasSession ? "Message Claude…" : "Message Claude: starts the session…"
                font: field.font
                color: thread.c.faint
            }
            // ⏎ sends, ⇧⏎ a new line
            Keys.onPressed: e => {
                if (TextKeys.key(e, field)) return
                if (e.key === Qt.Key_Escape) { field.focus = false; thread.leave(); e.accepted = true; return }
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                    const text = field.text.trim()
                    if (text) { thread.send(text); field.text = "" }
                    e.accepted = true
                }
            }
        }
        Text {
            id: sendGlyph
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("arrow-up")
            font.family: Icons.familyMedium; font.pixelSize: 16
            color: field.text.trim() ? thread.c.primary : thread.c.faint
            TapHandler { onTapped: { const t = field.text.trim(); if (t) { thread.send(t); field.text = "" } } }
        }
    }
}
