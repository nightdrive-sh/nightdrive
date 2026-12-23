import QtQuick
import Quickshell
import qs
import qs.kit as Kit

// Ferry's menu › Add Device (QrCard.qml): the page's QR code, what to do with it, and the address (a click copies it).
// It goes with the menu: closing it closes the menu. The menu makes the code (`ferry qr --svg`) and says when this
// shows (adding).
QrCard {
    id: addDialog
    required property var menu
    title: "Add Device"
    steps: ["Scan the code with the phone's camera", "Share › Add to Home Screen",
            "Open Ferry there and turn on notifications"]
    qr: menu.qr
    onClosing: menu.close()

    // The address: a click copies it ("Copied" for a moment)
    Kit.AppButton {
        c: addDialog.look; large: true
        maxWidth: addDialog.column.width
        glyph: addDialog.menu.flash === "url" ? "check" : "copy"
        label: addDialog.menu.flash === "url" ? "Copied"
            : addDialog.menu.st ? addDialog.menu.st.url.replace(/^https:\/\//, "").replace(/\/$/, "") : ""
        onClicked: { Quickshell.execDetached(["wl-copy", addDialog.menu.st.url]); addDialog.menu.flashOn("url") }
    }
    Text {
        width: addDialog.column.width
        wrapMode: Text.Wrap
        text: "Another computer: open the address in its browser"
        color: Theme.dim
        font { family: Theme.font; pixelSize: Theme.size.body }
    }
}
