import QtQuick
import qs
import qs.kit

// Where a message is written (#5147): a rounded field at the conversation's foot, an arrow at its end. ⏎ sends, ⇧⏎ a new line, Esc goes
// back to the sidebar (the window's keys: keyFilter). Disabled (the other one isn't here), it shows why as its
// placeholder and takes nothing.
Item {
    id: root
    required property QtObject c
    property string placeholder: ""
    property alias text: input.text
    property var keyFilter: null          // function(e): the window's keys first (Esc, PgUp)
    signal sent(string text)
    implicitHeight: box.height + 32
    function focusField() { input.forceActiveFocus() }
    readonly property bool typing: input.activeFocus

    Rectangle {
        id: box
        x: 20; width: parent.width - 40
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
            width: parent.width - 32 - sendGlyph.width - 8
            wrapMode: TextEdit.Wrap
            textFormat: TextEdit.PlainText     // a draft put back stays as typed: no tag turns rich, nothing is fetched
            font.family: root.c.font; font.pixelSize: Theme.size.text
            color: root.c.body
            selectionColor: root.c.textSel
            selectedTextColor: root.c.textSelText
            readOnly: !root.enabled
            Keys.onPressed: e => {
                if (root.keyFilter) { root.keyFilter(e); if (e.accepted) return }
                if (TextKeys.key(e, input)) return
                if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && !(e.modifiers & Qt.ShiftModifier)) {
                    e.accepted = true
                    root.send()
                }
            }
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
        Text {
            id: sendGlyph
            textFormat: Text.PlainText
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("arrow-up")
            font.family: Icons.familyMedium; font.pixelSize: 16
            color: input.text.trim() && root.enabled ? root.c.primary : root.c.faint
            TapHandler { onTapped: root.send() }
            HoverHandler { cursorShape: Qt.PointingHandCursor }
        }
    }
    function send() {
        if (input.text.trim() === "" || !root.enabled) return
        root.sent(input.text.trim())
        input.text = ""
    }
}
