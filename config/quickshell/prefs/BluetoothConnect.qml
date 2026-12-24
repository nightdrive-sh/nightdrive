import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting
import "../BluetoothDevices.js" as Bt

// What a pick of a Bluetooth device does, in the launcher's Settings › Bluetooth and Settings' window: connects it,
// disconnects the one connected, or pairs a new one. It says only how it ended; a passkey to type comes as a
// notification (hypr/scripts/bt-agent). The top bar's menu shows that itself, and has its own.
Scope {
    id: p
    required property var radio              // the BluetoothState with the devices
    property string busy: ""                // the device's address, while it works on one
    property string message: ""             // what failed, or what pairing waits for
    property string messageMac: ""          // the device that is about
    property bool reaching: false           // it was to be connected or paired, not disconnected
    signal changing()                       // something that shows is about to change

    function activate(d) {
        if (busy !== "") return
        // A device paired without bonding is paired anew (bt-pair --again), as in the menu; meanwhile the hint says how
        const again = Bt.needsRepair(d)
        changing()
        busy = messageMac = d.mac
        reaching = again || !d.connected
        message = again ? Bt.repairHint(d) : ""
        const pair = !again && !d.connected && !d.paired
        proc.run(Lasting.command(again ? [radio.pairScript, d.mac, "--again"] : pair ? [radio.pairScript, d.mac]
                                 : ["bluetoothctl", d.connected ? "disconnect" : "connect", d.mac]))
    }
    function clear() { message = "" }
    Connections {
        target: p.radio
        // Its headphones were off, and connected by themselves once switched on: the failure is no longer so
        function onListed() {
            if (p.busy === "" && p.reaching && p.message !== "" && p.radio.devices.some(d => d.mac === p.messageMac && d.connected && !Bt.needsRepair(d))) {
                p.changing()
                p.clear()
            }
        }
    }
    ShQueue {
        id: proc
        onDone: (job, text, code) => {
            p.changing()
            p.busy = ""
            const lines = text.replace(/\x1b\[[0-9;]*m/g, "").trim().split("\n")
            p.message = code !== 0 ? lines[lines.length - 1] || "It didn't work" : ""       // the pairing-mode hint goes too
            p.radio.refresh()
        }
    }
}
