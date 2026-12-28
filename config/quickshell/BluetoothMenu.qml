import QtQuick
import Quickshell
import Quickshell.Io
import "BluetoothDevices.js" as Bt

// Bluetooth: on/off, devices, connecting, scanning for devices. BluetoothState.qml reads them.
Column {
    id: m
    width: parent ? parent.width : 300
    spacing: 8

    BluetoothState {
        id: bt
        // e.g. connecting failed while the headphones were off, and they connected by themselves once switched on
        onListed: if (m.message !== "" && devices.some(d => d.mac === m.messageMac && d.connected)) m.message = ""
    }
    property string busy: ""
    property string message: ""
    property string messageMac: ""   // the device the error is about: it clears once that device is connected
    property string passkey: ""      // shown while pairing a keyboard that asks for it to be typed
    property string pairHint: ""     // what to do while pairing waits for the device (pairing mode)
    signal close()

    function activate(d) {
        if (m.busy !== "") return
        m.busy = d.mac; m.message = ""; m.messageMac = d.mac
        // A device paired without bonding is paired anew whatever its state: connected, it still does nothing
        const again = Bt.needsRepair(d)
        if (again || (!d.connected && !d.paired)) {
            m.pairHint = again ? Bt.repairHint(d) : ""
            pairProc.command = again ? [bt.pairScript, d.mac, "--again"] : [bt.pairScript, d.mac]
            pairProc.running = true
            return
        }
        actProc.environment = { "MAC": d.mac, "MODE": d.connected ? "disconnect" : "connect" }
        actProc.running = true
    }
    function done(ok, lastLine) {
        m.busy = ""
        if (!ok) m.message = lastLine
        bt.refresh()
    }
    Component.onCompleted: {
        bt.refresh()
        // A pairing goes on when the menu closes (bt-pair runs on its own): opened again, the menu follows it
        pairProc.command = [bt.pairScript, "--follow"]
        pairProc.running = true
    }

    Sh {
        id: actProc
        script: 'case "$MODE" in\n' +
                '  disconnect) bluetoothctl disconnect "$MAC" ;;\n' +
                '  connect) bluetoothctl connect "$MAC" ;;\n' +
                'esac'
        onResult: text => {
            const lines = text.trim().split("\n")
            m.done(actProc.exitCode === 0, lines[lines.length - 1])
        }
    }
    // Pairing (hypr/scripts/bt-pair: pair, check the bond, trust, connect) reads the output as it comes: a keyboard may
    // show a passkey to type on it, and that has to be on the screen while bluetoothctl waits, not after it
    Process {
        id: pairProc
        property string last: ""
        environment: ({ "BT_PAIR_SHOW": "1" })   // the menu shows the passkey: no notification while it is open
        stdout: SplitParser {
            onRead: line => {
                const l = line.replace(/\x1b\[[0-9;]*m/g, "").trim()
                if (l === "") return
                if (l.startsWith("__mac ")) { m.busy = m.messageMac = l.slice(6); return }
                pairProc.last = l
                const k = l.match(/(?:passkey|pin code)\D*(\d{4,6})/i)
                if (k) m.passkey = k[1]
            }
        }
        onExited: code => { m.passkey = ""; m.pairHint = ""; m.done(code === 0, pairProc.last) }
    }

    MenuHeader {
        width: parent.width
        title: "Bluetooth"
        showToggle: true
        checked: bt.powered
        onToggled: bt.toggle()
    }

    MenuNote {
        visible: !bt.powered
        text: "Bluetooth is off"
    }
    MenuNote {
        visible: bt.message !== ""
        variant: "danger"
        text: bt.message
    }
    MenuNote {
        visible: bt.powered && bt.shown.length === 0
        text: "No devices. Press Scan for devices."
    }

    // A long list (a scan in a busy place) scrolls: maxRows whole rows, no sliver of the next one, so the menu
    // stays on the screen
    Flickable {
        id: flick
        readonly property int maxRows: 8
        visible: bt.powered
        // Wider than the menu by the rows' highlight room (MenuRow's reach, 8), which the clip would cut off
        x: -8
        width: parent.width + 16
        height: Math.min(rows.implicitHeight, maxRows * (34 + rows.spacing) - rows.spacing)
        contentHeight: rows.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        TouchScroll { view: flick }
        Column {
            id: rows
            x: 8
            width: flick.width - 16
            spacing: 2
            Repeater {
                model: bt.powered ? bt.shown : []
                delegate: MenuRow {
                    required property var modelData
                    // Connected but without its key: not shown as working, and a click pairs it again
                    readonly property bool broken: Bt.needsRepair(modelData)
                    readonly property bool working: modelData.connected && !broken
                    width: parent.width
                    icon: Bt.iconFor(modelData)
                    label: modelData.name
                    active: working
                    checkIcon: working ? "check" : ""
                    hoverCheckIcon: working ? "unplug" : ""   // a click disconnects
                    busy: m.busy === modelData.mac
                    detail: broken ? "pair again"
                          : modelData.battery !== "" ? Bt.batteryText(modelData)
                          : (!modelData.paired ? "not paired" : "")
                    onClicked: m.activate(modelData)
                }
            }
        }
    }

    MenuButton {
        visible: bt.powered && bt.hidden.length > 0
        width: parent.width
        icon: bt.showHidden ? "eye-off" : "eye"
        label: bt.hiddenLabel
        onClicked: bt.showHidden = !bt.showHidden
    }

    MenuNote {
        visible: bt.broken.length > 0 && m.busy === "" && m.message === ""
        variant: "warning"
        text: bt.broken.length > 0 ? bt.broken[0].name + " is paired, but its key wasn't saved, so it can't connect. " +
                                    "Click it to pair it again." : ""
    }
    MenuNote {
        visible: m.pairHint !== ""
        variant: "warning"
        text: m.pairHint
    }
    MenuNote {
        visible: m.passkey !== ""
        variant: "warning"
        text: "Type " + m.passkey + " on the keyboard, then Enter"
    }
    MenuNote {
        visible: m.message !== ""
        variant: "danger"
        text: m.message
    }

    MenuButton {
        visible: bt.powered
        width: parent.width
        gap: 10   // no divider above it: the room sets it apart
        icon: "bluetooth-searching"
        label: bt.scanning ? "Scanning…" : "Scan for devices"
        onClicked: bt.scan()
    }
    MenuButton {
        width: parent.width
        icon: "settings"
        label: "Bluetooth settings…"
        onClicked: { Quickshell.execDetached(["blueman-manager"]); m.close() }
    }
}
