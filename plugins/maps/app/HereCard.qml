import QtQuick
import qs
import qs.kit

// What there is to say of where this computer is, over the map: that it is known only roughly, or why it isn't (Here's words).
AppFloatCard {
    id: root
    required property QtObject here
    signal settingsAsked()
    height: body.height + 24
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: w => w.accepted = true }
    Column {
        id: body
        x: 16; y: 12
        width: parent.width - x - 44
        spacing: 10
        Text {
            width: parent.width
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: root.here.words
            color: root.c.text; font.family: root.c.font; font.pixelSize: Theme.size.body
        }
        AppButton { visible: root.here.off; c: root.c; glyph: "settings"; label: "Settings"; cap: "⌘,"; onClicked: root.settingsAsked() }
    }
    AppIconButton {
        anchors { right: parent.right; rightMargin: 8; top: parent.top; topMargin: 8 }
        c: root.c; glyph: "x"; tip: "Close"; keys: "Esc"; tipAlign: "right"
        onClicked: root.here.clear()
    }
}
