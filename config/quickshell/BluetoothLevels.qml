import QtQuick
import Quickshell
import qs.prefs
import "BluetoothDevices.js" as Bt

// The launcher's Settings › Bluetooth: the top bar's BluetoothMenu as launcher rows, so the launcher doesn't hand over to
// the menu. Launcher.qml asks it like its other Levels files (levels, titles, parents, items, activate, footer, entered).
// The devices are read only while the level is open. Split from SystemLevels.qml (#1937).
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["bluetooth"]
    readonly property var titles: ({ bluetooth: "Settings › Bluetooth" })
    readonly property var parents: ({ bluetooth: "settings" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "systoggle") return "Enter: on/off"
        if (cur.kind === "btdev") return "Enter: " + (Bt.needsRepair(cur.dev) ? "pair again" : cur.connected ? "disconnect"
                                                     : cur.paired ? "connect" : "pair and connect")
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "bluetooth") { act.clear(); bt.refresh() }
    }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "bluetooth") return { all: btRows().map(row) }
        return []
    }

    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "systoggle" && it.key === "bluetooth") {
            sel()
            bt.toggle()
            return true
        }
        if (it.kind === "btdev") { sel(); act.activate(it.dev); return true }
        if (it.kind === "bthidden") { sel(); bt.showHidden = !bt.showHidden; return true }
        if (it.kind === "btscan") { sel(); bt.scan(); return true }
        return false
    }

    // ================= Bluetooth (BluetoothState.qml, as BluetoothMenu) =================
    BluetoothState { id: bt; active: s.shown && s.level === "bluetooth"; onChanging: s.sel() }
    BluetoothConnect { id: act; radio: bt; onChanging: s.sel() }
    function btRows() {
        const r = [{ kind: "systoggle", key: "bluetooth", name: "Bluetooth", glyph: bt.powered ? "bluetooth" : "bluetooth-off", switchOn: bt.powered }]
        if (bt.message !== "") r.push({ kind: "hint", name: bt.message })
        if (!bt.powered) return r
        r.push({ kind: "header", name: "Devices" })
        if (bt.shown.length === 0) r.push({ kind: "hint", name: "No devices: Scan for devices below" })
        for (const d of bt.shown) {
            const broken = Bt.needsRepair(d)   // connected but without its key: not shown as working
            r.push({ kind: "btdev", name: d.name, glyph: Bt.iconFor(d), dev: d, connected: d.connected, paired: d.paired,
                     summary: act.busy === d.mac ? "…" : broken ? "pair again" : d.battery !== "" ? Bt.batteryText(d)
                            : !d.paired ? "not paired" : undefined,
                     trailGlyph: d.connected && !broken && act.busy !== d.mac ? "check" : undefined })
        }
        if (bt.broken.length > 0 && act.busy === "" && act.message === "")
            r.push({ kind: "hint", name: bt.broken[0].name + " is paired, but its key wasn't saved, so it can't connect: Enter pairs it again" })
        if (act.message !== "") r.push({ kind: "hint", name: act.message })
        r.push({ kind: "header", name: "More" })
        if (bt.hidden.length > 0)
            r.push({ kind: "bthidden", name: bt.hiddenLabel, glyph: bt.showHidden ? "eye-off" : "eye" })
        r.push({ kind: "btscan", name: "Scan for devices", glyph: "bluetooth-searching", summary: bt.scanning ? "scanning…" : undefined, extra: "pair new add" },
               { kind: "action", name: "Bluetooth settings…", glyph: "settings", cmd: ["blueman-manager"] })
        return r
    }
}
