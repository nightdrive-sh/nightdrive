import QtQuick
import Quickshell
import Quickshell.Wayland
import qs
import qs.kit as Kit

// Ferry's menu › Add Device: in the middle of the screen, over everything, in a window of its own that goes with the
// menu. The page's QR code (dark modules on white: the iPhone camera reads it from the screen), what to do with it,
// and the address (a click copies it). A click outside, × or Esc closes it and the menu. The menu makes the code
// (`ferry qr --svg`) and says when this shows (adding). Its × and the address are the apps' kit's buttons, as Claude's
// confirm card (#4917, #4978).
PanelWindow {
    id: addDialog
    required property var menu
    anchors { top: true; bottom: true; left: true; right: true }
    color: Qt.rgba(0, 0, 0, 0.6)   // the dim behind, as AirPods settings
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    onVisibleChanged: if (visible) addKeys.forceActiveFocus()
    MouseArea { anchors.fill: parent; onClicked: addDialog.menu.close() }
    Kit.AppLook { id: look }
    Item {
        id: addKeys
        focus: true
        Keys.onEscapePressed: addDialog.menu.close()
    }
    Rectangle {
        anchors.centerIn: parent
        width: 720
        height: Math.max(qrBox.height, addText.height) + 56
        radius: 14
        color: Theme.bg
        border { width: 1; color: Theme.border }
        MouseArea { anchors.fill: parent }   // a click on the card doesn't close it
        Rectangle {
            id: qrBox
            x: 28; y: 28
            width: 240; height: 240; radius: 14
            color: "white"
            Image {
                anchors { fill: parent; margins: 12 }
                source: addDialog.menu.qr !== "" ? "file://" + addDialog.menu.qr : ""
                sourceSize: Qt.size(432, 432)
                smooth: false
                cache: false
            }
        }
        // Bigger text than a menu's: it's read from across the desk, phone in hand
        Column {
            id: addText
            anchors { left: qrBox.right; leftMargin: 28; right: parent.right; rightMargin: 28; top: qrBox.top }
            spacing: 16
            Text {
                text: "ADD DEVICE"
                color: Theme.primary
                font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.medium; letterSpacing: 1.2 }
            }
            Repeater {
                model: ["Scan the code with the phone's camera", "Share › Add to Home Screen",
                        "Open Ferry there and turn on notifications"]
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
            Item { width: 1; height: 4 }
            // The address: a click copies it ("Copied" for a moment)
            Kit.AppButton {
                c: look; large: true
                maxWidth: parent.width
                glyph: addDialog.menu.flash === "url" ? "check" : "copy"
                label: addDialog.menu.flash === "url" ? "Copied"
                    : addDialog.menu.st ? addDialog.menu.st.url.replace(/^https:\/\//, "").replace(/\/$/, "") : ""
                onClicked: { Quickshell.execDetached(["wl-copy", addDialog.menu.st.url]); addDialog.menu.flashOn("url") }
            }
            Text {
                width: parent.width
                wrapMode: Text.Wrap
                text: "Another computer: open the address in its browser"
                color: Theme.dim
                font { family: Theme.font; pixelSize: Theme.size.body }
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
                onClicked: addDialog.menu.close()
            }
        }
    }
}
