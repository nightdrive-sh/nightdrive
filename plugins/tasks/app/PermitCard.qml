import QtQuick
import qs

// What Claude waits to be allowed (a turn's auto mode would ask: permit.py), over the message field: the tool and
// what it would run, with Allow and Deny. The turn waits until one is pressed.
Rectangle {
    id: card
    required property var c
    property var ask: null              // { tool, input } (runs.asking)
    signal answered(bool allow)

    visible: ask !== null
    height: visible ? col.implicitHeight + 28 : 0
    radius: 12
    color: Qt.rgba(c.warning.r, c.warning.g, c.warning.b, 0.1)
    border.width: 1
    border.color: Qt.rgba(c.warning.r, c.warning.g, c.warning.b, 0.45)

    // The part of the input that says what it does: a command, a file, a page; else the input itself, short
    function what(a) {
        if (!a) return ""
        const i = a.input || {}
        return i.command || i.file_path || i.path || i.url || i.pattern || JSON.stringify(i).slice(0, 400)
    }

    Column {
        id: col
        x: 16; y: 14
        width: parent.width - 32
        spacing: 10
        Row {
            spacing: 8
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("shield-alert")
                font.family: Icons.familyLight; font.pixelSize: 15
                color: card.c.warning
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "Claude wants to use " + (card.ask ? card.ask.tool : "")
                font.family: card.c.font; font.pixelSize: 13; font.weight: Font.DemiBold
                color: card.c.title
            }
        }
        Text {
            width: parent.width
            text: card.what(card.ask)
            textFormat: Text.PlainText
            wrapMode: Text.WrapAnywhere
            maximumLineCount: 6
            elide: Text.ElideRight
            font.family: card.c.mono; font.pixelSize: 12
            color: card.c.accent
        }
        Row {
            spacing: 10
            Button { c: card.c; strong: true; glyph: "check"; text: "Allow"; onClicked: card.answered(true) }
            Button { c: card.c; glyph: "x"; text: "Deny"; onClicked: card.answered(false) }
        }
    }
}
