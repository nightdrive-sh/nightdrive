import Quickshell
import qs
import qs.prefs
import "BluetoothDevices.js" as Bt

// Bluetooth: the switch, the devices and the scan (the launcher's BluetoothLevels, the top bar's menu: BluetoothState)
SettingsPage {
    id: page
    function read() { bt.refresh() }
    BluetoothState { id: bt; active: page.active }
    BluetoothConnect { id: act; radio: bt }

    readonly property var devices: bt.shown.map(d => {
        const broken = Bt.needsRepair(d), busy = act.busy === d.mac      // broken: connected but without its key, not shown as working
        return { id: d.mac, comes: true, kind: "action", name: d.name, glyph: Bt.iconFor(d), off: act.busy !== "", run: () => act.activate(d),
                 mark: d.connected && !broken && !busy ? "check" : "",
                 text: busy ? "…" : broken ? "Pair again" : d.battery !== "" ? Bt.batteryText(d) : d.connected ? "Connected" : d.paired ? "" : "Not paired",
                 note: act.message !== "" && act.messageMac === d.mac ? act.message : broken ? "Its key wasn’t saved, so it can’t connect" : undefined }
    })
    // What failed on a device the list no longer has, on the switch
    readonly property bool lost: act.message !== "" && !bt.shown.some(d => d.mac === act.messageMac)

    controls: ({
        "bluetooth-on": { kind: "switch", glyph: bt.powered ? "bluetooth" : "bluetooth-off", on: bt.powered, set: () => bt.toggle(), off: !bt.seen, note: bt.message || (lost ? act.message : undefined) },
        "bluetooth-devices": { kind: "list", none: !bt.seen ? "" : bt.powered ? "None" : "Bluetooth is off", rows: bt.powered ? devices : [] },
        "bluetooth-scan": { kind: "action", text: bt.scanning ? "Scanning…" : "", off: !bt.powered || bt.scanning, run: () => bt.scan() },
        "bluetooth-hidden": { kind: "switch", on: bt.showHidden, set: on => bt.showHidden = on, off: !bt.powered, note: bt.hidden.length ? bt.hidden.length + " found" : undefined },
        "bluetooth-settings": { kind: "action", opens: true, run: () => Quickshell.execDetached(["blueman-manager"]) }
    })
}
