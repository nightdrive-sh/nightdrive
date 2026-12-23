import QtQuick
import Quickshell
import qs
import qs.kit as Kit

// VNC Display's connect card (Settings › Other displays › a device › Show QR code, VncDisplayLevels.qml), a QrCard as
// Ferry's Add Device. The QR code is a vnc:// link with the address (`vnc-display qr`), which the device's camera opens
// in its VNC app; the user name and password are beside it, to type into the app once. Only while asked for: the
// launcher closes for it, and closing it removes the QR code's file.
QrCard {
    id: card
    property var info: null                   // the device's show --json
    property string fail: ""                  // why there isn't a QR code
    property string copied: ""                // the value just copied: its line says so for a moment
    readonly property string cmdPath: Qt.resolvedUrl("bin/vnc-display").toString().replace(/^file:\/\//, "")

    function show(i) { info = i; qr = ""; fail = ""; qrProc.command = [cmdPath, "qr", i.name]; qrProc.running = true; visible = true }
    function close() {
        visible = false
        if (qr !== "") Quickshell.execDetached(["rm", "-f", qr])
        qr = ""; info = null; copied = ""
    }
    // A line's Copy, or ⌘C for the password (Hyprland sends Ctrl+Insert). The password past the clipboard history
    // and cleared after 45 s (ClipCopy.qml), as the launcher's password row
    function copy(v, sensitive) {
        clip.copy(v, sensitive)
        copied = v
        copiedTimer.restart()
    }

    visible: false
    title: "Connect " + (info ? info.name : "")
    steps: ["Scan the code with the device's camera, and open it in the VNC app",
            "Or add the connection by hand with the address below",
            "Type the user and password when it asks, and let it remember them (Copy beside each, or ⌘C the password)"]
    note: fail || "…"
    cardWidth: 760
    quiet: 14
    spacing: 14
    gap: 2
    onClosing: close()
    onKeyPressed: event => {
        if (event.key === Qt.Key_Return) { close(); event.accepted = true }
        else if ((event.modifiers & Qt.ControlModifier) && (event.key === Qt.Key_C || event.key === Qt.Key_Insert) && info) {
            copy(info.password, true); event.accepted = true
        }
    }

    Timer { id: copiedTimer; interval: 1500; onTriggered: card.copied = "" }
    ClipCopy { id: clip }
    Sh {
        id: qrProc
        onResult: text => {
            const t = text.trim()
            if (t.startsWith("/")) card.qr = t; else card.fail = t.replace(/^vnc-display: /, "") || "No QR code: is qrencode installed?"
        }
    }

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
            width: card.column.width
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
                c: card.look; quiet: true
                glyph: line.done ? "check" : "copy"
                label: line.done ? "Copied" : "Copy"
                cap: line.secret ? "⌘C" : ""
                onClicked: card.copy(line.modelData[1], line.secret)
            }
        }
    }
}
