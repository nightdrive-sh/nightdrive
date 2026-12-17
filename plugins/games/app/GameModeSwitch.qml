import QtQuick
import qs
import qs.kit

// The switch of Game Mode while playing at the window's top right (#4589), drawn as Settings' switches (Toggle.qml).
// Its words say the choice, not the moment, so the switch on with no game running is no contradiction: "Game Mode while
// playing", then "Game Mode · Active" while it is, or "Always on" when Settings has it so. Beside the tabs there may be
// less room: then "Game Mode", or the gamepad alone, lit while active, and the tip has the rest. Sizes follow the
// window (k), as the view tabs' do. In the controller's mode Y, the button that turns it, stands before it, as LB and RB
// do by the tabs. toggled() on a click.
Item {
    id: root
    required property QtObject c
    required property string mode         // off | playing | always
    required property bool active         // on now
    property bool busy: false
    property real k: 1
    property bool tv: false
    property real room: Infinity          // px it may take
    signal toggled()

    readonly property bool on: mode !== "off"
    readonly property string words: mode === "always" ? "Game Mode  ·  Always on"
                                  : active ? "Game Mode  ·  Active" : "Game Mode while playing"
    readonly property real wordsRoom: room - track.width - row.spacing - (tv ? cap.implicitWidth + row.spacing : 0)
    readonly property string shown: full.width <= wordsRoom ? words : brief.width <= wordsRoom ? brief.text : ""
    readonly property color tone: on && active ? c.primary : on || hover.hovered ? c.title : c.dim
    implicitWidth: row.implicitWidth
    implicitHeight: Math.round(28 * k)

    TextMetrics { id: full; text: root.words; font: label.font }
    TextMetrics { id: brief; text: "Game Mode"; font: label.font }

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
            id: label
            visible: root.shown !== ""
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: root.shown
            color: root.tone
            font { family: root.c.font; pixelSize: Theme.px(13 * root.k) }
        }
        Text {
            visible: root.shown === ""
            anchors.verticalCenter: parent.verticalCenter
            textFormat: Text.PlainText
            text: Icons.g("gamepad-2")
            color: root.tone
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
        text: root.mode === "always"
              ? "Game Mode is always on, as chosen in Settings. It disables CPU power saving, and consumes more power and battery."
              : "Game Mode disables CPU power saving while a game runs, so it stutters less. Consumes more power and battery."
    }
}
