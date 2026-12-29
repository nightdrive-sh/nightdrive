import QtQuick
import qs

// What a look of AppSettingsBar stands for, and how much of it there is when that is given
Item {
    id: root
    required property QtObject c
    property string look
    property string text
    property string amount: ""
    implicitWidth: 18 + words.implicitWidth
    implicitHeight: Math.max(17, words.implicitHeight)
    AppSettingsBar { anchors.verticalCenter: parent.verticalCenter; c: root.c; width: 12; height: 10; all: 1; parts: [{ look: root.look, value: 1 }] }
    Text {
        id: words
        x: 18; width: root.width - x - (number.visible ? number.width + 8 : 0)
        textFormat: Text.PlainText; elide: Text.ElideRight
        text: root.text; font.family: root.c.font; font.pixelSize: Theme.size.small; color: root.amount ? root.c.text : root.c.dim
    }
    Text {
        id: number
        visible: root.amount !== ""
        anchors.right: parent.right
        textFormat: Text.PlainText
        text: root.amount; font.family: root.c.font; font.pixelSize: Theme.size.small; font.features: { "tnum": 1 }; color: root.c.text
    }
}
