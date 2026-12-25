pragma Singleton
import QtQuick
import Quickshell
import qs
import qs.kit

// Maps' settings (SettingsPanel, ⌘,): Nightdrive's shared ones, the area maps (docs/sync.md). lib/prefs.py reads the same for
// the terminal and Claude.
Singleton {
    readonly property var modes: ["car", "bike", "foot"]
    // How a route begins, "" for the way used last
    readonly property string mode: modes.includes(file.values.mode) ? file.values.mode : ""
    // "km", "miles", or "" for Settings › Region's
    readonly property string units: ["km", "miles"].includes(file.values.units) ? file.values.units : ""
    readonly property bool regionImperial: ["us", "uk"].includes(Regional.key)
    readonly property bool imperial: units ? units === "miles" : regionImperial
    function setMode(m) { file.set({ mode: m || null }) }
    function setUnits(u) { file.set({ units: u || null }) }
    NdSettings { id: file; area: "maps" }
}
