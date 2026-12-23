import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland
import qs.kit as Kit

// A code to type on another device, in the middle of the screen: AirPlay's PIN when an iPhone connects
// (plugins/airplay-receiver), LocalSend's when a phone sends (plugins/localsend/lib/codes.py). A notification of it went unnoticed, and the device waits for it. Floats as the Claude
// writes card does (ClaudeWrite.qml); Esc, the button or a click outside closes it, and so does the sender once the
// code has been typed (close), or `timeout` passing.
//   qs ipc call code open <glyph> <title> <code> <text>   (glyph: a Lucide name; not "show": qs reads that as its own)
//   qs ipc call code close
// (Not named *Menu.qml: shell.qml treats those as top bar menus.)
DialogWindow {
    id: win

    // --- Tunables ---
    readonly property int timeout: 120000   // ms: the device has given up long before

    property string glyph: ""
    property string title: ""
    property string code: ""
    property string text: ""

    function show(g, t, c, x) {
        glyph = g; title = t; code = c; text = x
        const f = Hyprland.focusedMonitor
        screen = (f && Quickshell.screens.find(s => s.name === f.name)) || Quickshell.screens[0]
        present()
        expire.restart()
    }
    function hide() { open = false; expire.stop() }

    IpcHandler {
        target: "code"
        function open(glyph: string, title: string, code: string, text: string): void { win.show(glyph, title, code, text) }
        function close(): void { win.hide() }
    }
    Timer { id: expire; interval: win.timeout; onTriggered: win.hide() }

    cardWidth: Math.min(360, width - 32)
    cardHeight: body.implicitHeight + 36
    color: "transparent"
    WlrLayershell.namespace: "code-dialog"
    onClickedOutside: hide()
    onKey: e => {
        if (e.key !== Qt.Key_Escape && e.key !== Qt.Key_Return && e.key !== Qt.Key_Enter) return
        win.hide()
        e.accepted = true
    }

    // The apps' look, for Close: the kit's AppButton with its key as a cap, as ClaudeConfirm.qml's (#4974)
    Kit.AppLook { id: look }

    Column {
        id: body
        x: 18; y: 18
        width: parent.width - 36
        spacing: 14

        DialogHead {
            width: parent.width
            glyph: win.glyph; title: win.title; line: win.text; wraps: true
        }

        // The digits apart, so they read one by one while typed on the phone
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: win.code.split("").join(" ")
            color: Theme.title
            font { family: Theme.font; pixelSize: Theme.px(44); weight: Theme.weight.demibold }
        }

        // Esc on its cap; Enter closes it too (keys above)
        Kit.AppButton {
            anchors.right: parent.right
            c: look; large: true
            glyph: "x"; label: "Close"; cap: "Esc"
            onClicked: win.hide()
        }
    }
}
