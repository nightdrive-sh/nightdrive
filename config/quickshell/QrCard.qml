import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.kit as Kit

// A QR code to scan with a phone, in the middle of the screen, over everything: the code (dark modules on white: a
// camera reads it from the screen), beside it the title, the numbered steps and, under them, the card's own items
// (Ferry's Add Device: the address; VNC Display's: the address, user and password). × , Esc or a click outside asks to
// close it (closing). Its buttons are the apps' kit's, as Claude's confirm card (#4917, #4978); `look` is their AppLook.
PanelWindow {
    id: card
    property string title: ""
    property var steps: []
    property string qr: ""            // the code's file (an SVG), "" while there is none
    property string note: ""          // in the code's place till there is one
    property int cardWidth: 720
    property int quiet: 12            // the white around the code
    property int spacing: 16          // between the lines beside it
    property int gap: 4               // more of it between the steps and the card's own items
    readonly property alias look: look
    readonly property alias column: lines   // what the card's own items are as wide as
    default property alias content: extra.data
    signal closing()
    signal keyPressed(var event)

    anchors { top: true; bottom: true; left: true; right: true }
    color: Qt.rgba(0, 0, 0, 0.6)   // the dim behind, as AirPods settings
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    onVisibleChanged: if (visible) keys.forceActiveFocus()
    MouseArea { anchors.fill: parent; onClicked: card.closing() }
    Kit.AppLook { id: look }
    Item {
        id: keys
        focus: true
        Keys.onEscapePressed: card.closing()
        Keys.onPressed: event => card.keyPressed(event)
    }
    Rectangle {
        anchors.centerIn: parent
        width: card.cardWidth
        height: Math.max(box.height, lines.height) + 56
        radius: 14
        color: Theme.bg
        border { width: 1; color: Theme.border }
        MouseArea { anchors.fill: parent }   // a click on the card doesn't close it
        Rectangle {
            id: box
            x: 28; y: 28
            width: 240; height: 240; radius: 14
            color: "white"
            Image {
                anchors { fill: parent; margins: card.quiet }
                source: card.qr !== "" ? "file://" + card.qr : ""
                sourceSize: Qt.size(2 * width, 2 * height)
                smooth: false
                cache: false
            }
            Text {
                anchors { fill: parent; margins: 20 }
                visible: card.qr === ""
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: card.note
                textFormat: Text.PlainText
                color: Theme.bg   // dark on the white box
                font { family: Theme.font; pixelSize: Theme.size.body }
            }
        }
        // Bigger text than a menu's: it's read from across the desk, phone in hand
        Column {
            id: lines
            anchors { left: box.right; leftMargin: 28; right: parent.right; rightMargin: 28; top: box.top }
            spacing: card.spacing
            Text {
                text: card.title.toUpperCase()
                textFormat: Text.PlainText
                color: Theme.primary
                font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.medium; letterSpacing: 1.2 }
            }
            Repeater {
                model: card.steps
                delegate: Row {
                    required property string modelData
                    required property int index
                    width: parent.width
                    spacing: 12
                    Text {
                        text: index + 1
                        color: Theme.primary
                        font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.medium }
                    }
                    Text {
                        width: parent.width - 24
                        wrapMode: Text.Wrap
                        text: modelData
                        color: Theme.text
                        font { family: Theme.font; pixelSize: Theme.size.lead }
                    }
                }
            }
            Column {
                id: extra
                width: parent.width
                topPadding: card.spacing + card.gap
                spacing: card.spacing
            }
        }
        // ×, its key beside it as a cap
        Row {
            anchors { right: parent.right; rightMargin: 14; top: parent.top; topMargin: 14 }
            spacing: 6
            Kit.KeyCap { anchors.verticalCenter: parent.verticalCenter; c: look; keys: "Esc" }
            Kit.AppIconButton {
                anchors.verticalCenter: parent.verticalCenter
                c: look; glyph: "x"; glyphSize: 16
                tip: "Close"; tipAlign: "right"
                onClicked: card.closing()
            }
        }
    }
}
