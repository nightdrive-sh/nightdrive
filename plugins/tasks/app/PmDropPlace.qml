import QtQuick
import qs

// The project manager's place at the foot of a narrow window's list, while something is dragged over it (TextDrop,
// #6349): the manager is out of sight there, and no key can bring it during a drag. Held on it for a moment, stayed()
// brings the manager forward; let go on it, the drop goes into its message at once.
Rectangle {
    id: root
    required property QtObject c
    property bool shown: false
    property bool lit: false             // the drag is over it
    signal stayed()

    // Whether d (a drag in item's coordinates) is on it
    function over(item, d) {
        if (!shown) return false
        const p = item.mapToItem(root, d.x, d.y)
        return p.x >= 0 && p.y >= 0 && p.x < width && p.y < height
    }

    visible: shown
    height: 72; radius: 14
    color: c.solid
    border.color: c.primary; border.width: lit ? 2 : 1
    Rectangle {
        anchors.fill: parent; radius: parent.radius
        color: Qt.rgba(root.c.primary.r, root.c.primary.g, root.c.primary.b, root.lit ? 0.16 : 0.05)
    }
    Row {
        anchors.centerIn: parent
        spacing: 10
        Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g("message-circle"); font.family: Icons.family; font.pixelSize: 18
            color: root.c.primary
        }
        Text {
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: root.lit ? "Drop into the Project Manager's message" : "Project Manager"
            font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.medium
            color: root.c.primary
        }
    }
    Timer { running: root.shown && root.lit; interval: 500; onTriggered: root.stayed() }
}
