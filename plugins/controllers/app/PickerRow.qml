import QtQuick
import qs
import qs.kit

// An action to pick: its icon, name and room, and what its thing is at now; under its group's heading when it is the
// group's first. The one the control has is ticked.
Item {
    id: root
    required property var picker
    required property var modelData
    required property int index
    property string now: ""
    readonly property QtObject c: picker.c
    readonly property bool heads: modelData.group !== "" && (index === 0 || picker.rows[index - 1].group !== modelData.group)
    readonly property bool has: modelData.action === picker.action
    signal clicked()
    width: ListView.view ? ListView.view.width : 0
    height: row.height + (heads ? 32 : 0)
    Text {
        textFormat: Text.PlainText
        visible: root.heads
        x: 10; width: parent.width - 20
        y: 12
        elide: Text.ElideRight
        text: root.modelData.group
        font.family: root.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
        color: root.c.faint
    }
    AppRow {
        id: row
        c: root.c
        width: parent.width
        anchors.bottom: parent.bottom
        height: 34
        selected: root.picker.typing && root.picker.at === root.index
        marked: !root.picker.typing && root.has
        active: root.picker.typing
        Text {
            id: glyph
            textFormat: Text.PlainText
            x: 10; anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(root.modelData.icon)
            font.family: Icons.familyLight; font.pixelSize: 16
            color: root.has ? root.c.accent : root.c.dim
        }
        Text {
            id: name
            textFormat: Text.PlainText
            anchors { left: glyph.right; leftMargin: 11; verticalCenter: parent.verticalCenter }
            width: Math.min(implicitWidth, right.x - x - 8)
            elide: Text.ElideRight
            text: root.modelData.name
            font.family: root.c.font; font.pixelSize: Theme.size.text
            font.weight: root.has ? Theme.weight.medium : Theme.weight.normal
            color: root.has ? root.c.title : root.c.text
        }
        Text {
            textFormat: Text.PlainText
            anchors { left: name.right; leftMargin: 8; right: right.left; rightMargin: 8; baseline: name.baseline }
            elide: Text.ElideRight
            text: root.modelData.area
            font.family: root.c.font; font.pixelSize: Theme.size.small
            color: root.c.faint
        }
        Row {
            id: right
            anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
            spacing: 8
            Text {
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: root.now
                font.family: root.c.font; font.pixelSize: Theme.size.small
                font.features: { "tnum": 1 }
                color: root.c.faint
            }
            Text {
                textFormat: Text.PlainText
                visible: root.has
                anchors.verticalCenter: parent.verticalCenter
                text: Icons.g("check")
                font.family: Icons.familyLight; font.pixelSize: 15
                color: root.c.accent
            }
        }
        TapHandler { onTapped: root.clicked() }
    }
}
