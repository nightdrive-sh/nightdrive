import QtQuick
import Quickshell
import qs

// "Connect to NAME" in the Launcher's search (#5058): another of one's own computers' screen in a window, the same as
// Screens in Tailscale's menu, for the same computers (ConnectScreens: on, and known to run Nightdrive's desktop). Rows
// for the root search only, no page of its own. plugin-parts lists it while the Tailscale plugin is on; Launcher.qml asks
// it like its own level files.
Item {
    id: c
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    readonly property var levels: []
    readonly property var titles: ({})
    readonly property var parents: ({})

    function footer(level, query) { return "" }
    function opened() { ConnectScreens.read() }   // the list as it is now, read from files here only (no waiting on it)
    function entered(level) {}
    function shiftActivate(it) {}
    function items(level, q) { return [] }

    // Its window open here (#5059): Connect brings it forward, and "Close NAME's screen" ends it
    function rootRows() {
        const rows = ConnectScreens.screens.map(m => ({
            item: { kind: "connectscreen", name: "Connect to " + m.name, glyph: "monitor", host: m.name, from: "Tailscale",
                    footer: m.open ? "Enter: bring its window forward" : "Enter: its screen in a window" },
            text: "Connect to " + m.name,
            extra: m.name + " screen remote desktop vnc view share computer"
        }))
        return rows.concat(ConnectScreens.screens.filter(m => m.open).map(m => ({
            item: { kind: "connectclose", name: "Close " + m.name + "'s screen", glyph: "x", host: m.name, from: "Tailscale",
                    footer: "Enter: close its window, ending the share on both computers" },
            text: "Close " + m.name + "'s screen",
            extra: m.name + " screen remote desktop vnc close end stop disconnect"
        })))
    }

    // The Launcher closes; "Connecting" and an error come as notifications (connect --detach)
    function activate(it) {
        if (it.kind !== "connectscreen" && it.kind !== "connectclose") return false
        launcher.open = false
        if (it.kind === "connectclose") ConnectScreens.close(it.host)
        else ConnectScreens.open(it.host)
        return true
    }
}
