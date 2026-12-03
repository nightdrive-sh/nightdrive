import QtQuick
import qs
import qs.kit

// A row's count of its inner tasks (0/8) in every list view (#4120, #4175), while some are open:
// a click opens them under the row, another closes them (InnerFold). The chevron says which way it goes. A soft
// ground of the theme colour, as the number chip beside it, so it reads as a thing to click; a click here never
// opens the row (ReleaseWithinBounds takes the press, as NumberChip's).
Rectangle {
    id: chip
    required property var c
    property int done: 0
    property int total: 0
    property bool open: false
    signal toggled()

    // The size of the number and type chips beside it (NumberChip, KindChip, #4292)
    implicitWidth: row.implicitWidth + 14
    implicitHeight: 20
    radius: height / 2
    color: Qt.rgba(c.primary.r, c.primary.g, c.primary.b, hover.hovered ? 0.3 : open ? 0.2 : 0.12)
    Behavior on color { ColorAnimation { duration: 90 } }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: Icons.g(chip.open ? "chevron-down" : "chevron-right")
            font.family: Icons.family; font.pixelSize: 11
            color: label.color
        }
        Text {
            id: label
            anchors.verticalCenter: parent.verticalCenter
            text: chip.done + "/" + chip.total
            font.family: chip.c.font; font.pixelSize: Theme.size.small; font.weight: Theme.weight.medium
            color: hover.hovered ? chip.c.title : chip.c.primary
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    TapHandler {
        gesturePolicy: TapHandler.ReleaseWithinBounds
        onTapped: chip.toggled()
    }
}
