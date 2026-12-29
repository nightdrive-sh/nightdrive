import QtQuick
import qs

// Bars of one scale under each other, each with its name and how much it is, and what their looks stand for:
// { all, rows: [{ name, amount, parts (AppSettingsBar's) }], keys: [[look, text]] }
Column {
    id: root
    required property QtObject c
    property var bars
    readonly property bool small: width < 400
    spacing: 12
    Repeater {
        model: root.bars ? root.bars.rows : []
        Item {
            id: row
            required property var modelData
            width: root.width; height: Math.max(17, name.height)
            Text { id: name; anchors.verticalCenter: parent.verticalCenter; width: root.small ? 64 : 74; elide: Text.ElideRight; textFormat: Text.PlainText; text: row.modelData.name; font.family: root.c.font; font.pixelSize: Theme.size.body; color: root.c.text }
            AppSettingsBar { anchors { left: name.right; right: amount.left; rightMargin: 8; verticalCenter: parent.verticalCenter } c: root.c; parts: row.modelData.parts; all: root.bars ? root.bars.all : 1 }
            Text { id: amount; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: root.small ? 52 : 60; horizontalAlignment: Text.AlignRight; textFormat: Text.PlainText; text: row.modelData.amount; font.family: root.c.font; font.pixelSize: Theme.size.body; font.features: { "tnum": 1 }; color: root.c.dim }
        }
    }
    Flow {
        width: parent.width
        spacing: 16
        Repeater { model: root.bars ? root.bars.keys : []; AppSettingsBarKey { required property var modelData; c: root.c; look: modelData[0]; text: modelData[1]; width: implicitWidth } }
    }
}
