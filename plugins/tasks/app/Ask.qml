import QtQuick
import qs
import qs.kit

// One question over the dimmed window, answered in a field: a new task's title, a project's folder. ⏎ answers, Esc
// or a click outside goes back. ask(title, hint, initial, then): then gets the text, trimmed.
Rectangle {
    id: ask
    required property var c
    property string title: ""
    property string hint: ""
    property var then: null
    visible: false
    color: c.scrim

    function open(t, h, initial, done) {
        title = t; hint = h; then = done
        field.text = initial || ""
        visible = true
        field.forceActiveFocus()
        field.selectAll()
    }
    function close() { visible = false; then = null }

    TapHandler { onTapped: ask.close() }
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.22
        width: Math.min(560, parent.width - 80)
        height: col.implicitHeight + 56
        radius: 16
        color: ask.c.solid
        border.width: 1
        border.color: ask.c.line
        TapHandler {}   // a click inside stays inside
        Column {
            id: col
            x: 28; y: 28
            width: parent.width - 56
            spacing: 14
            Text {
                text: ask.title
                font.family: ask.c.font; font.pixelSize: 17; font.weight: Font.DemiBold
                color: ask.c.title
            }
            Rectangle {
                width: parent.width
                height: 44
                radius: 10
                color: ask.c.raised
                border.width: 1
                border.color: field.activeFocus ? Qt.rgba(ask.c.primary.r, ask.c.primary.g, ask.c.primary.b, 0.6) : ask.c.divider
                TextInput {
                    id: field
                    anchors.fill: parent
                    anchors.leftMargin: 14; anchors.rightMargin: 14
                    verticalAlignment: TextInput.AlignVCenter
                    clip: true
                    font.family: ask.c.font; font.pixelSize: 15
                    color: ask.c.title
                    selectionColor: ask.c.sel
                    Keys.onPressed: e => {
                        if (TextKeys.key(e, field)) return
                        if (e.key === Qt.Key_Escape) { ask.close(); e.accepted = true }
                        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) {
                            const done = ask.then, text = field.text.trim()
                            ask.close()
                            if (done && text) done(text)
                            e.accepted = true
                        }
                    }
                }
            }
            Text {
                visible: ask.hint !== ""
                width: parent.width
                wrapMode: Text.WordWrap
                text: ask.hint
                font.family: ask.c.font; font.pixelSize: 13
                color: ask.c.dim
            }
        }
    }
}
