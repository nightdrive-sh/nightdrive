import QtQuick
import qs
import qs.kit
import "Mention.js" as Mention

// Where a message is written (#5147): a rounded field at the conversation's foot, an arrow at its end. ⏎ sends, ⇧⏎ a new line, Esc goes
// back to the sidebar (the window's keys: keyFilter). Disabled (the other one isn't here), it shows why as its
// placeholder and takes nothing.
Item {
    id: root
    required property QtObject c
    property string placeholder: ""
    property alias text: input.text
    property var keyFilter: null          // function(e): the window's keys first (Esc, PgUp)
    // Who @ offers and who an "@nick" is sent to (#5226): function() → { people [{ nick, here, self }], spoke, me }, or null
    property var mentionSource: null
    signal sent(string text)
    // The field's room at the sides, ConversationView's column's (colLeft, colRight), and under it: more than over it, as
    // the sides are wide (#5714)
    property real side: 20
    property real sideEnd: 20
    readonly property int foot: 28
    implicitHeight: box.y + box.height + foot
    function focusField() { input.forceActiveFocus() }
    // A draft back in the field (ChatDrafts), the cursor after it. putting: it isn't the user who writes
    property bool putting: false
    function put(t) { putting = true; input.text = t; input.cursorPosition = input.length; putting = false }
    function write(t) { input.forceActiveFocus(); input.insert(input.cursorPosition, t) }
    // Mention from a name's menu (#5227): "nick: " at the start, the cursor after all that is written
    function mention(nick) { const r = Mention.address(input.text, nick); input.text = r.text; input.cursorPosition = r.cursor }
    readonly property bool typing: input.activeFocus

    Rectangle {
        id: box
        x: root.side; width: parent.width - root.side - root.sideEnd
        y: 14
        height: Math.min(input.implicitHeight, 140) + 22
        radius: 12
        color: root.c.raised
        opacity: root.enabled ? 1 : 0.6
        border.color: input.activeFocus ? Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, 0.5) : "transparent"
        border.width: 1
        TextEdit {
            id: input
            x: 16; y: 11
            width: sendGlyph.x - 4 - x
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText     // a draft put back stays as typed: no tag turns rich, nothing is fetched
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.body
            selectionColor: root.c.textSel
            selectedTextColor: root.c.textSelText
            readOnly: !root.enabled
            Keys.onPressed: e => {
                // The names @ offers take their keys first; Esc closes them alone, until another @
                if (mentions.key(e)) return
                if (e.key === Qt.Key_Escape && mentions.shown) { root.dismissedAt = root.at.start; mentions.names = []; e.accepted = true; return }
                if (root.keyFilter) { root.keyFilter(e); if (e.accepted) return }
                if (TextKeys.key(e, input)) return
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                    e.accepted = true
                    root.send()
                }
            }
            onTextChanged: root.lookUp()
            onCursorPositionChanged: root.lookUp()
            Text {
                visible: input.text === ""
                text: root.placeholder
                textFormat: Text.PlainText
                font: input.font
                color: root.c.faint
            }
        }
        TapHandler { onTapped: input.forceActiveFocus() }
        HoverHandler { cursorShape: Qt.IBeamCursor }
        // Send, at the field's end as in Claude's conversations (Jari, #5180): lit once there is something to send
        // The kit's arrow (#5186), the same as Claude's: a fill and the hand under the pointer
        AppSendButton {
            id: sendGlyph
            c: root.c
            anchors.right: parent.right; anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            ready: input.text.trim() !== "" && root.enabled
            onClicked: root.send()
        }
    }
    MentionList {
        id: mentions
        c: root.c
        visible: input.activeFocus && names.length > 0
        x: box.x + 8; y: box.y - height - 6
        z: 2
        onPicked: nick => {
            if (!root.at) return
            const r = Mention.pick(input.text, root.at.start, input.cursorPosition, nick)
            input.text = r.text
            input.cursorPosition = r.cursor
            names = []
        }
    }
    // The @ being typed ({ start, prefix }) and the names it offers; one closed with Esc stays closed at its place
    property var at: null
    property int dismissedAt: -1
    function lookUp() {
        // The @ first: the people and who spoke last (every line read) only while one is being typed
        at = mentionSource ? Mention.query(input.text, input.cursorPosition) : null
        if (!at) dismissedAt = -1
        const src = at && at.start !== dismissedAt ? mentionSource() : null
        mentions.names = src ? Mention.candidates(src.people, at.prefix, src.spoke, src.me, 6) : []
    }
    function send() {
        if (input.text.trim() === "" || !root.enabled) return
        let text = input.text.trim()
        // "@nick" of someone here goes as IRC writes it; a command's words (/topic, /kick) are left as typed, /me's not
        const src = mentionSource ? mentionSource() : null
        if (src && !/^\/(?!me\s|\/)/i.test(text)) text = Mention.rewrite(text, src.people.map(p => p.nick))
        root.sent(text)
        input.text = ""
    }
}
