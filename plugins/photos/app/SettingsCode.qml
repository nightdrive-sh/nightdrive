import QtQuick
import qs

// A code of a few digits, a box for each. One field drawn as boxes, so a pasted code fills them all and ⌫ goes from box to box
Item {
    id: root
    required property QtObject c
    property int digits: 6
    property bool wrong: false
    property alias input: field
    readonly property alias text: field.text
    readonly property bool whole: field.text.length === digits
    signal accepted()
    signal escaped()
    readonly property int gap: width < 380 ? 7 : 10
    readonly property real side: Math.min(58, (width - (digits - 1) * gap) / digits)
    implicitHeight: Math.round(side * 1.14)
    function clear() { field.text = "" }
    Row {
        spacing: root.gap
        opacity: root.enabled ? 1 : 0.45
        Repeater {
            model: root.digits
            Rectangle {
                id: box
                required property int index
                readonly property bool at: field.activeFocus && index === Math.min(root.digits - 1, field.text.length)
                width: root.side; height: root.height; radius: 10
                color: root.c.raised
                border.width: at ? 2 : 1
                border.color: at ? root.c.primary : root.wrong ? root.c.danger : root.c.line
                Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: field.text[box.index] || ""; font.family: root.c.font; font.pixelSize: Theme.size.title; font.weight: Theme.weight.demibold; font.features: { "tnum": 1 }; color: root.c.title }
            }
        }
    }
    TextInput {
        id: field
        anchors.fill: parent
        opacity: 0
        selectionColor: root.c.textSel; selectedTextColor: root.c.textSelText
        activeFocusOnTab: true
        inputMethodHints: Qt.ImhDigitsOnly
        // What isn't a digit falls away, so "123 456" pasted is the code. No maximumLength: it would cut that before this
        onTextChanged: { const got = text.replace(/\D/g, "").slice(0, root.digits); if (got !== text) text = got; cursorPosition = text.length }
        Keys.onPressed: e => {
            if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) { if (!e.isAutoRepeat) root.accepted() }
            else if (e.key === Qt.Key_Escape) root.escaped()
            else if ([Qt.Key_Left, Qt.Key_Right, Qt.Key_Home, Qt.Key_End].includes(e.key)) {}       // always at the end
            else return
            e.accepted = true
        }
    }
}
