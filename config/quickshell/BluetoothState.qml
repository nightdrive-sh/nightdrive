import QtQuick
import Quickshell
import "BluetoothDevices.js" as Bt

// Bluetooth as the top bar's BluetoothMenu and the launcher's Settings › Bluetooth (BluetoothLevels) both read it: the
// radio, the devices and the scan. Read only while `active`. Uses bluetoothctl. What a click on a device does is each
// one's own: the menu shows a pairing's passkey, the launcher only how it ended.
// A value is set only when it changed, and changing() comes first: the launcher builds its rows anew from it and keeps its
// selection over that. (A Repeater needs neither: the same plain data leaves its rows as they are.)
Scope {
    id: s
    property bool active: true
    signal changing()
    signal listed()                  // the devices were read, changed or not

    property bool powered: LastState.bluetooth
    onPoweredChanged: LastState.bluetooth = powered
    property var devices: []         // [{ mac, connected, paired, bonded, battery, named, icon, name }] (BluetoothDevices.js)
    property var order: ({})         // when each device not paired was first listed, which keeps its row in place (Bt.parse)
    // Nameless devices (Bt.isHidden) are listed only with "Show hidden devices"
    property bool showHidden: false
    readonly property var hidden: devices.filter(Bt.isHidden)
    readonly property var shown: showHidden ? devices : devices.filter(d => hidden.indexOf(d) < 0)
    readonly property string hiddenLabel: (showHidden ? "Hide unnamed devices" : "Show hidden devices") + " (" + hidden.length + ")"
    // The input devices paired without bonding, which do nothing until paired again (Bt.needsRepair)
    readonly property var broken: shown.filter(Bt.needsRepair)
    property bool scanning: false
    readonly property string pairScript: Quickshell.env("HOME") + "/.config/hypr/scripts/bt-pair"

    // What one read found, together: a changing() for each value would have the launcher keep the selection the first one's
    // new rows had already lost
    function put(found) {
        const keys = Object.keys(found).filter(k => JSON.stringify(found[k]) !== JSON.stringify(s[k]))
        if (keys.length === 0) return
        s.changing()
        for (const k of keys) s[k] = found[k]
    }
    function refresh() { powerProc.running = true; listProc.running = true }
    function toggle() {
        powered = !powered
        Quickshell.execDetached(["bluetoothctl", "power", powered ? "on" : "off"])
    }
    function scan() {
        if (scanning || !powered) return
        scanning = true
        scanProc.running = true
    }
    Timer { interval: 2500; repeat: true; running: s.active; onTriggered: s.refresh() }
    Sh {
        id: powerProc
        // Without bluetoothd (the sandbox, a VM) bluetoothctl aborts or hangs
        script: 'systemctl is-active -q bluetooth 2>/dev/null && bluetoothctl show'
        onResult: text => s.put({ powered: /Powered:\s*yes/.test(text) })
    }
    Sh {
        id: listProc
        script: Bt.LIST_SCRIPT
        onResult: text => { s.put({ devices: Bt.parse(text, s.order) }); s.listed() }
    }
    Sh {
        id: scanProc
        // Headphones' names (e.g. AirPods) can take a while to arrive, a controller is put in pairing mode after
        // pressing Scan: the list fills in as they do (refresh timer). Bt.SCAN_SECONDS says why it is a minute
        command: ["bluetoothctl", "--timeout", String(Bt.SCAN_SECONDS), "scan", "on"]
        onResult: text => { s.changing(); s.scanning = false; s.refresh() }
    }
}
