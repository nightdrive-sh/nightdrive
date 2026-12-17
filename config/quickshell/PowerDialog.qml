import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.kit as Kit

// Power dialog in the middle of the screen: Lock, Sleep, Log out, Restart, Shut down.
// Opened by the power button (Touch ID key, hypr/bindings.lua):  qs ipc call power toggle
// ←/→ (or Tab) select, Enter/Space activates, Esc or a click outside closes. The dialog itself is the confirmation.
// (Not named *Menu.qml: shell.qml treats those as top bar menus.)
PanelWindow {
    id: win
    property bool open: false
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

    function show() { index = actions.length - 1; open = true; keys.forceActiveFocus() }
    function run(i) { open = false; Quickshell.execDetached(actions[i].cmd) }
    function step(d) { index = (index + d + actions.length) % actions.length }

    IpcHandler {
        target: "power"
        function toggle(): void { if (win.open) win.open = false; else win.show() }
        function close(): void { win.open = false }
    }

    visible: open
    anchors { top: true; bottom: true; left: true; right: true }
    color: "#99000000"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

    MouseArea { anchors.fill: parent; onClicked: win.open = false }

    Item {
        id: keys
        focus: true
        Keys.onPressed: e => {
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
    }

    Rectangle {
        anchors.centerIn: parent
        width: body.implicitWidth + 48
        height: body.implicitHeight + 48
        // The kit's dialog card, as ClaudeConfirm's (#4917): radius 14 and a 1 px edge (#4976)
        radius: 14
        color: Theme.launcherBg
        border.color: Theme.primary
        border.width: 1
        MouseArea { anchors.fill: parent }

        Column {
            id: body
            anchors.centerIn: parent
            spacing: 20
            Row {
                id: row
                spacing: 12
                Repeater {
                    model: win.actions
                    Rectangle {
                        id: tile
                        required property var modelData
                        required property int index
                        readonly property bool current: win.index === index
                        width: 132; height: 132
                        radius: 12
                        color: current ? Theme.sel : area.containsMouse ? Theme.hover : "transparent"
                        border.color: current ? Theme.primary : "transparent"
                        border.width: 2
                        Column {
                            anchors.centerIn: parent
                            spacing: 14
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: Icons.g(tile.modelData.glyph)
                                color: tile.current ? Theme.accent : Theme.text
                                font { family: Icons.family; pixelSize: 40 }
                            }
                            Text {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: tile.modelData.name
                                color: tile.current ? Theme.accent : Theme.text
                                font { family: Theme.font; pixelSize: Theme.size.lead }
                            }
                        }
                        MouseArea {
                            id: area
                            anchors.fill: parent
                            hoverEnabled: true
                            onEntered: win.index = tile.index
                            onClicked: win.run(tile.index)
                        }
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
}
