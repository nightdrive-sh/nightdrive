import QtQuick
import QtQuick.Layouts
import qs

// A search line: the search glyph and a field with a quiet placeholder. It is a focus scope, so forceActiveFocus() puts the
// cursor in the field. Return, ↓ and Esc are the app's to decide: they come out as signals.
FocusScope {
    id: root
    required property QtObject c
    property string placeholder: "Search"
    property alias text: input.text
    property alias cursorPosition: input.cursorPosition     // kept over a reload (AppKeep)
    property int pixelSize: Theme.size.text
    property int reach: 14      // px around the line where a click still lands in the field, so the whole box takes it
    // Out of sight while closed, though it still takes the keyboard (/, ⌘F): no height, no clicks. A narrow list's head
    // (Mail, Inbox, Notes, #4404) has a search button instead, and shows the field while it has the focus or words
    property bool collapsed: false
    property var keyFilter: null    // function(e): sees each key before the field (Mail's ⌥F); e.accepted = true takes it
    signal edited()
    signal returnPressed()
    signal downPressed()
    signal escapePressed()
    // An app that took the keys from the field itself (Tasks' keysBack) left the scope with nothing to give them to: a
    // second search had no cursor, and its Esc did nothing (#5691)
    onActiveFocusChanged: if (activeFocus) input.focus = true
    implicitHeight: collapsed ? 0 : 30
    opacity: collapsed ? 0 : 1
    // A click beside the text (the glyph, the empty end, the space around) puts the cursor at the end of what's there;
    // one on the text itself is the field's own, to place the cursor or select
    MouseArea {
        enabled: !root.collapsed
        anchors.fill: parent
        anchors.margins: -root.reach
        cursorShape: Qt.IBeamCursor
        onPressed: { input.forceActiveFocus(); input.cursorPosition = input.text.length }
    }
    RowLayout {
        anchors.fill: parent
        spacing: 10
        Text { textFormat: Text.PlainText; text: Icons.g("search"); font.family: Icons.family; font.pixelSize: 15; color: root.c.faint }
        TextInput {
            id: input
            Layout.fillWidth: true
            clip: true      // a text longer than the field scrolls inside it, not out over the glyph (#5897)
            focus: true
            color: root.c.text; font.family: root.c.font; font.pixelSize: root.pixelSize
            selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
            Text {
                textFormat: Text.PlainText
                visible: !input.text
                width: input.width; elide: Text.ElideRight      // a narrow window cuts it short instead of past the field
                text: root.placeholder; color: root.c.faint; font: input.font
            }
            onTextEdited: root.edited()
            // Return, ↓ and Esc here too, after keyFilter: Keys' own onReturnPressed and the like run before
            // onPressed and took them, so keyFilter never saw them (#4775). The keypad's Enter is Return.
            Keys.onPressed: e => {
                if (root.keyFilter) { e.accepted = false; root.keyFilter(e); if (e.accepted) return }
                e.accepted = true
                if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) root.returnPressed()
                // Ctrl ↓ is the sidebar's next row, as Ctrl ↑ its previous one: AppKeys has them (#5694)
                else if (e.key === Qt.Key_Down && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier))) root.downPressed()
                else if (e.key === Qt.Key_Escape) root.escapePressed()
                else { e.accepted = false; TextKeys.key(e, input) }
            }
        }
    }
}
