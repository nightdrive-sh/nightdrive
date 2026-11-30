import QtQuick
import qs
import qs.kit
import "Kinds.js" as Kinds

// A task's type on its row (#3898): a small chip with the type's glyph and name in its tint, after the number. Only
// shown when the task has one: an untyped task's row is as before.
Rectangle {
    id: chip
    required property var c
    property string kind: ""
    readonly property color tint: Kinds.tint(c, kind)

    visible: Kinds.of(kind) !== null
    implicitWidth: row.implicitWidth + 14
    implicitHeight: 20
    radius: height / 2
    color: Qt.rgba(tint.r, tint.g, tint.b, 0.13)

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g((Kinds.of(chip.kind) || {}).icon || "tag")
            font.family: Icons.familyLight; font.pixelSize: 11
            color: chip.tint
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Kinds.label(chip.kind)
            font.family: chip.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
            color: chip.tint
        }
    }
}
