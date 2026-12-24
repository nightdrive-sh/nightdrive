import QtQuick
import Quickshell
import "BatteryInfo.js" as Info

// Battery: charging state and time remaining (upower), the battery's details (topbar/scripts/sysinfo battery:
// power draw, temperature, health = capacity left of the original, cycles, voltage, age), and Low Power Mode's switch
// (hypr/scripts/low-power: tuned's power-saver until the charger goes in). Screen brightness is in
// DisplayMenu, the keyboard's backlight in the launcher's Settings › Display.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 10

    property var read: Info.parse("")   // upower's { percent, state, timeText }
    readonly property var now: Info.shownState(read, bat)
    readonly property int percent: now.percent
    readonly property string state: now.state
    property var bat: null           // sysinfo battery
    property string low: ""          // Low Power Mode: on | off ("" until read, or without power-profiles-daemon)
    signal close()


    function refresh() { battProc.running = true; detailProc.running = true; lowProc.running = true }
    Component.onCompleted: refresh()
    Timer { interval: 3000; repeat: true; running: true; onTriggered: m.refresh() }

    Sh {
        id: battProc
        script: Info.SCRIPT
        onResult: text => m.read = Info.parse(text)
    }
    Sh {
        id: detailProc
        command: ["bash", "-c", "~/.config/topbar/scripts/sysinfo battery"]
        onResult: text => { try { m.bat = JSON.parse(text) } catch (e) { m.bat = null } }
    }

    Sh {
        id: lowProc
        script: 'l="$HOME/.config/hypr/scripts/low-power"; "$l" status --json'
        onResult: text => { try { const j = JSON.parse(text); m.low = j.available ? j.state : "" } catch (e) { m.low = "" } }
    }

    MenuHeader { width: parent.width; title: "Battery" }

    // The battery drawn large (BatteryShape), the percentage after it: the fill's colour shows charging / low, and a bolt
    // sits inside it while charging
    readonly property color battColor: m.state === "charging" ? Theme.accent : (m.percent <= 10 ? Theme.danger : (m.percent <= 20 ? Theme.warning : Theme.primary))

    Column {
        width: parent.width
        spacing: 7   // the battery and the status line below it
        Row {
            width: parent.width
            spacing: 14
            BatteryShape {
                width: parent.width - pct.width - parent.spacing
                height: 34
                anchors.verticalCenter: parent.verticalCenter
                level: m.percent
                color: m.battColor
                bolt: m.state === "charging"
            }
            Text {
                id: pct
                anchors.verticalCenter: parent.verticalCenter
                text: m.percent + "%"
                color: Theme.text
                font { family: Theme.font; pixelSize: Theme.px(18); bold: true }
            }
        }
        MenuNote {
            text: [Info.stateText(m.state), Info.timeLeft(m.now)].filter(t => t).join(" · ")
        }
        MenuNote { variant: "warning"; text: Info.weakCharger(m.bat) }   // plugged in, and it drains all the same
    }

    MenuSwitchRow {
        visible: m.low !== ""
        icon: "leaf"
        iconColor: checked ? Theme.warning : Theme.text
        gap: 10
        label: "Low Power Mode"
        checked: m.low === "on"
        onToggled: {
            m.low = checked ? "off" : "on"
            Quickshell.execDetached([Quickshell.env("HOME") + "/.config/hypr/scripts/low-power", m.low, "--by", "menu"])
        }
    }

    MenuSection { visible: m.bat !== null; apart: true; title: "Details" }
    Column {
        visible: m.bat !== null
        width: parent.width
        spacing: 2
        Repeater {
            model: Info.details(m.bat)
            delegate: MenuRow {
                required property var modelData
                width: parent.width
                height: 28
                interactive: false
                icon: modelData.icon
                label: modelData.label
                detail: modelData.detail
                danger: !!modelData.danger
            }
        }
    }
}
