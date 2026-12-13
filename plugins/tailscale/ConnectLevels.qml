import QtQuick
import Quickshell
import qs

// "Connect to NAME" in the Launcher's search (#5058): another of one's own computers' screen in a window, the same as
// Screen in Tailscale's menu, for the same computers (ConnectScreens: on, and known to run Nightdrive's desktop). Rows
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

    function rootRows() {
        return ConnectScreens.screens.map(m => ({
            item: { kind: "connectscreen", name: "Connect to " + m.name, glyph: "monitor", host: m.name, from: "Tailscale",
                    footer: "Enter: its screen in a window" },
            text: "Connect to " + m.name,
            extra: m.name + " screen remote desktop vnc view share computer"
        }))
    }

    // The Launcher closes; "Connecting" and an error come as notifications (connect --detach)
    function activate(it) {
        if (it.kind !== "connectscreen") return false
        launcher.open = false
        ConnectScreens.open(it.host)
        return true
    }
}
