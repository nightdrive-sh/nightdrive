import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs
import qs.kit as Kit

// VNC Display's connect card (Settings › Other displays › a device › Show QR code, VncDisplayLevels.qml): in the middle of the
// screen, over everything, as Ferry's Add Device. The QR code is a vnc:// link with the address (`vnc-display qr`),
// which the device's camera opens in its VNC app; the user name and password are beside it, to type into the app once. Only while asked for: the launcher closes for it, and Esc, × or a click outside closes it and removes the
// QR code's file. Its × and Copy buttons are the apps' kit's, their keys as caps, as Claude's confirm card (#4917, #4978).
PanelWindow {
    id: card
    property var info: null                   // the device's show --json
    property string qr: ""                    // the QR code's SVG once made
    property string fail: ""                  // why there isn't one
    property string copied: ""                // the value just copied: its line says so for a moment
    readonly property string cmdPath: Qt.resolvedUrl("bin/vnc-display").toString().replace(/^file:\/\//, "")

    function show(i) { info = i; qr = ""; fail = ""; qrProc.command = [cmdPath, "qr", i.name]; qrProc.running = true; visible = true }
    function close() {
        visible = false
        if (qr !== "") Quickshell.execDetached(["rm", "-f", qr])
        qr = ""; info = null; copied = ""
    }
    // A line's Copy, or ⌘C for the password (Hyprland sends Ctrl+Insert). The password past the clipboard history
    // and cleared after 45 s, as the launcher's password row (RowCopy.copyText)
    function copy(v, sensitive) {
        if (sensitive) clipper.createObject(card, { input: v })
        else Quickshell.execDetached(["wl-copy", v])
        copied = v
        copiedTimer.restart()
    }
    Timer { id: copiedTimer; interval: 1500; onTriggered: card.copied = "" }
    Kit.AppLook { id: look }

    visible: false
    anchors { top: true; bottom: true; left: true; right: true }
    color: Qt.rgba(0, 0, 0, 0.6)   // the dim behind, as Ferry's card
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    onVisibleChanged: if (visible) keys.forceActiveFocus()
    MouseArea { anchors.fill: parent; onClicked: card.close() }
    Item {
        id: keys
        focus: true
        Keys.onEscapePressed: card.close()
        Keys.onReturnPressed: card.close()
        Keys.onPressed: event => {
            if ((event.modifiers & Qt.ControlModifier) && (event.key === Qt.Key_C || event.key === Qt.Key_Insert) && card.info) {
                card.copy(card.info.password, true); event.accepted = true
            }
        }
    }

    // The password on the shell's stdin, kept in its variable, not in its arguments: a command line is readable by every
    // user in /proc/PID/cmdline, for the 45 s it waits (#1926). printf and [ are builtins, so it's in no other's either.
    // The 45 s clear runs in a background subshell, detached: destroying the Process kills its bash, and the card or a
    // Quickshell reload within the 45 s left the password in the clipboard (#4759). One per copy, gone once wl-copy has it
    Component {
        id: clipper
        Process {
            property string input
            running: true
            stdinEnabled: true
            command: ["bash", "-c", 'IFS= read -r -d "" p; printf %s "$p" | wl-copy --sensitive; { sleep 45; [ "$(wl-paste -n 2>/dev/null)" = "$p" ] && wl-copy --clear; } </dev/null >/dev/null 2>&1 & disown']
            onStarted: { write(input); input = ""; stdinEnabled = false }   // the end of stdin ends the read
            onExited: destroy()
        }
    }

    Sh {
        id: qrProc
        onResult: text => {
            const t = text.trim()
            if (t.startsWith("/")) card.qr = t; else card.fail = t.replace(/^vnc-display: /, "") || "No QR code: is qrencode installed?"
        }
    }

    Rectangle {
        anchors.centerIn: parent
        width: 760
        height: Math.max(qrBox.height, steps.height) + 56
        radius: 14
        color: Theme.bg
        border { width: 1; color: Theme.border }
        MouseArea { anchors.fill: parent }   // a click on the card doesn't close it
        // Dark modules on white: a phone's camera reads it from the screen
        Rectangle {
            id: qrBox
            x: 28; y: 28
            width: 240; height: 240; radius: 14
            color: "white"
            Image {
                anchors { fill: parent; margins: 14 }
                source: card.qr !== "" ? "file://" + card.qr : ""
                sourceSize: Qt.size(424, 424)
                smooth: false
                cache: false
            }
            Text {
                anchors { fill: parent; margins: 20 }
                visible: card.qr === ""
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: card.fail !== "" ? card.fail : "…"
                color: Theme.bg   // dark on the white box
                font { family: Theme.font; pixelSize: Theme.size.body }
            }
        }
        // Bigger text than a menu's: it's read from across the desk, device in hand
        Column {
            id: steps
            anchors { left: qrBox.right; leftMargin: 28; right: parent.right; rightMargin: 28; top: qrBox.top }
            spacing: 14
            Text {
                text: "CONNECT " + (card.info ? card.info.name.toUpperCase() : "")
                color: Theme.primary
                font { family: Theme.font; pixelSize: Theme.size.lead; weight: Theme.weight.medium; letterSpacing: 1.2 }
            }
            Repeater {
                model: ["Scan the code with the device's camera, and open it in the VNC app",
                        "Or add the connection by hand with the address below",
                        "Type the user and password when it asks, and let it remember them (Copy beside each, or ⌘C the password)"]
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
            Item { width: 1; height: 2 }
            Repeater {
                model: !card.info ? [] : [["Address", card.info.tailscale + ":" + card.info.port],
                                       ["User", card.info.username], ["Password", card.info.password]]
                // Each value with a small Copy after it: "Copied" for a moment after, and the password's ⌘C as its cap
                // The buttons in a column at the right; a long address ends in an ellipsis before them
                delegate: Item {
                    id: line
                    required property var modelData
                    readonly property bool secret: modelData[0] === "Password"
                    readonly property bool done: card.copied !== "" && card.copied === modelData[1]
                    width: parent.width
                    height: Math.max(value.implicitHeight, copyButton.height)
                    Text {
                        id: name
                        anchors.verticalCenter: parent.verticalCenter
                        width: 100
                        text: line.modelData[0]
                        color: Theme.dim
                        font { family: Theme.font; pixelSize: Theme.size.lead }
                    }
                    Text {
                        id: value
                        anchors { left: name.right; leftMargin: 16; right: copyButton.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        elide: Text.ElideRight
                        text: line.modelData[1]
                        color: Theme.accent
                        font { family: Theme.font; pixelSize: Theme.size.display; weight: Theme.weight.medium; letterSpacing: line.secret ? 2 : 0 }
                    }
                    Kit.AppButton {
                        id: copyButton
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        c: look; quiet: true
                        glyph: line.done ? "check" : "copy"
                        label: line.done ? "Copied" : "Copy"
                        cap: line.secret ? "⌘C" : ""
                        onClicked: card.copy(line.modelData[1], line.secret)
                    }
                }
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
                onClicked: card.close()
            }
        }
    }
}
