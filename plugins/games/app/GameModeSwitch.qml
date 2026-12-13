import QtQuick
import qs
import qs.kit

// Game Mode's switch at the window's top right (#4589), the one of Settings (Toggle.qml). Its sizes follow the window
// (k), as the view tabs' do. Where the words don't fit beside the tabs (room), the gamepad stands for them. In the
// controller's mode Y, the button that turns it, stands before it, as LB and RB do by the tabs. toggled() on a click.
Item {
    id: root
    required property QtObject c
    required property bool on
    property bool busy: false
    property real k: 1
    property bool tv: false
    property real room: Infinity          // px it may take
    signal toggled()

    readonly property bool named: room >= words.implicitWidth + track.width + row.spacing
                                          + (tv ? cap.implicitWidth + row.spacing : 0)
    implicitWidth: row.implicitWidth
    implicitHeight: Math.round(28 * k)

    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        spacing: Math.round(9 * root.k)
        KeyCap {
            id: cap
            visible: root.tv
            anchors.verticalCenter: parent.verticalCenter
            c: root.c; keys: "Y"; capSize: Math.round(22 * root.k)
        }
        Text {
            id: words
            visible: root.named
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: "Game Mode"
            color: root.on || hover.hovered ? root.c.title : root.c.dim
            font { family: root.c.font; pixelSize: Theme.px(13 * root.k) }
        }
        Text {
            visible: !root.named
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g("gamepad-2")
            color: root.on || hover.hovered ? root.c.title : root.c.dim
            font { family: Icons.familyLight; pixelSize: Math.round(16 * root.k) }
        }
        Item {
            id: track
            anchors.verticalCenter: parent.verticalCenter
            width: Math.round(toggle.width * root.k); height: Math.round(toggle.height * root.k)
            Toggle {
                id: toggle
                anchors.centerIn: parent
                scale: root.k
                checked: root.on
                busy: root.busy
            }
        }
    }
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
    // Over the switch's own, so its words take a click too
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: if (!root.busy) root.toggled() }
    Tip {
        x: parent.width - width; y: parent.height + 8
        c: root.c; hovered: hover.hovered; keys: root.tv ? "" : "m"
        maxWidth: 330; wrap: true
        text: "Game Mode disables CPU power saving so the games stutter less. Consumes more power and battery."
    }
}
