import QtQuick
import qs
import qs.kit

// The search in the bar, in the file's name's place while it is open (⌘F, /): the words, how many matches ("3 / 12",
// "No matches"), the one before and the next (⇧⏎ ⏎), and × to close it (Esc). Search.qml searches; this only types.
Item {
    id: root
    required property QtObject c
    required property QtObject search        // Search.qml
    property alias text: field.text
    signal edited(string text)
    signal step(int d)
    signal closed()
    implicitHeight: 34

    function focusField() { field.forceActiveFocus() }
    readonly property bool typing: field.activeFocus

    Rectangle {
        anchors.fill: parent
        radius: 8
        color: root.c.raised
        border.color: field.activeFocus ? root.c.primary : root.c.line
    }
    AppSearchField {
        id: field
        anchors.left: parent.left; anchors.leftMargin: 12
        anchors.right: tally.left; anchors.rightMargin: 10
        anchors.verticalCenter: parent.verticalCenter
        c: root.c
        placeholder: "Search the text"
        onEdited: root.edited(text)
        onReturnPressed: root.step(1)
        onDownPressed: root.step(1)
        onEscapePressed: root.closed()
        // ⇧⏎ the match before, ↑ too
        keyFilter: e => {
            if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && (e.modifiers & Qt.ShiftModifier)) { root.step(-1); e.accepted = true }
            else if (e.key === Qt.Key_Up) { root.step(-1); e.accepted = true }
        }
    }
    Row {
        id: tally
        anchors.right: parent.right; anchors.rightMargin: 4
        anchors.verticalCenter: parent.verticalCenter
        spacing: 2
        Text {
            anchors.verticalCenter: parent.verticalCenter
            rightPadding: 6
            visible: root.search.query !== ""
            text: root.search.found < 1 ? "No matches"
                : root.search.shown > 0 ? root.search.shown + " / " + root.search.found : String(root.search.found)
            font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }
            color: root.search.found < 1 ? root.c.danger : root.c.dim
        }
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.width >= 280
            c: root.c; glyph: "chevron-up"; tip: "The match before"; keys: "⇧⏎"; tipAlign: "right"
            enabled: root.search.found > 0
            onClicked: root.step(-1)
        }
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.width >= 280
            c: root.c; glyph: "chevron-down"; tip: "The next match"; keys: "⏎"; tipAlign: "right"
            enabled: root.search.found > 0
            onClicked: root.step(1)
        }
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; glyph: "x"; tip: "Close the search"; keys: "Esc"; tipAlign: "right"
            onClicked: root.closed()
        }
    }
}
