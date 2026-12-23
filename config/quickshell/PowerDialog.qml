import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit as Kit

// Power dialog in the middle of the screen: Lock, Sleep, Log out, Restart, Shut down.
// Opened by the power button (Touch ID key, hypr/bindings.lua):  qs ipc call power toggle
// ←/→ (or Tab) select, Enter/Space activates, Esc or a click outside closes. The dialog itself is the confirmation.
// (Not named *Menu.qml: shell.qml treats those as top bar menus.)
DialogWindow {
    id: win
    property int index: actions.length - 1     // Shut down is selected when the dialog opens

    // Each asks the signal bus first (hypr/scripts/power, #3753): a rule may hold it with a card (HoldCard.qml) or do
    // something else instead; with none, or no bus, it happens at once. Log out, Restart and Shut down then play their
    // sound and wait for it (hypr/scripts/session-end)
    readonly property string power: Quickshell.env("HOME") + "/.config/hypr/scripts/power"
    readonly property var actions: [
        { name: "Lock",      glyph: "lock",      cmd: [win.power, "lock", "--by", "button"] },
        { name: "Sleep",     glyph: "moon",      cmd: [win.power, "sleep", "--by", "button"] },
        { name: "Log out",   glyph: "log-out",   cmd: [win.power, "logout", "--by", "button"] },
        { name: "Restart",   glyph: "rotate-cw", cmd: [win.power, "restart", "--by", "button"] },
        { name: "Shut down", glyph: "power",     cmd: [win.power, "shutdown", "--by", "button"] }
    ]

    function show() { index = actions.length - 1; present() }
    function run(i) { open = false; Quickshell.execDetached(actions[i].cmd) }
    function step(d) { index = (index + d + actions.length) % actions.length }

    IpcHandler {
        target: "power"
        function toggle(): void { if (win.open) win.open = false; else win.show() }
        function close(): void { win.open = false }
    }

    cardWidth: body.implicitWidth + 48
    cardHeight: body.implicitHeight + 48
    onClickedOutside: open = false
    onKey: e => {
        if (e.key === Qt.Key_Escape) win.open = false
        else if (e.key === Qt.Key_Left || e.key === Qt.Key_Backtab) win.step(-1)
        else if (e.key === Qt.Key_Right || e.key === Qt.Key_Tab) win.step(1)
        // Not a repeat: a held key from before the dialog opened mustn't shut down (#4760, as #4753 in the launcher)
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) {
            if (!e.isAutoRepeat) win.run(win.index)
        }
        else return
        e.accepted = true
    }

    Column {
        id: body
        anchors.centerIn: parent
        spacing: 20
        Row {
            spacing: 12
            Repeater {
                model: win.actions
                DialogTile {
                    required property var modelData
                    required property int index
                    width: 132; height: 132
                    glyph: modelData.glyph; name: modelData.name
                    current: win.index === index
                    onEntered: win.index = index
                    onClicked: win.run(index)
                }
            }
        }
        // The keys as the apps' caps: a power button opens it, and nothing on it said the keyboard works (#4976)
        Kit.KeyCap {
            anchors.horizontalCenter: parent.horizontalCenter
            keys: "← → {select}  ⏎ {choose}  Esc {close}"
        }
    }
}
