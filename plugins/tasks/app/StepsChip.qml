import QtQuick
import qs
import qs.kit
import "Status.js" as Status

// A row's mark for the steps the user does themselves (lib/steps.py, #4205): "1 step" in the warning's tint, after the
// type's chip, while any is not ticked, so a command to run isn't missed in Needs you before its Done. Its page lists
// them with the commands; the Done asks about them too.
Rectangle {
    id: chip
    required property var c
    property var task: ({})
    readonly property int count: Status.openSteps(task).length
    readonly property color tint: c.warning

    visible: count > 0
    implicitWidth: row.implicitWidth + 14
    implicitHeight: 20
    radius: height / 2
    color: Qt.rgba(tint.r, tint.g, tint.b, 0.15)

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g("square-terminal")
            font.family: Icons.familyLight; font.pixelSize: 11
            color: chip.tint
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: chip.count === 1 ? "1 step" : chip.count + " steps"
            font.family: chip.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
            color: chip.tint
        }
    }
    HoverHandler { id: hover }
    Tip {
        x: 0; y: parent.height + 8
        c: chip.c; maxWidth: 420; hovered: hover.hovered
        text: "Yours to do: " + Status.openSteps(chip.task).map(s => s.text).join("; ")
    }
}
