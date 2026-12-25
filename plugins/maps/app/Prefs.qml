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
    // What charging points show: a plug ("ccs", "type2", "chademo", "" for any) and the least power in kW, 0 for any
    readonly property var plugs: ["", "ccs", "type2", "chademo"]
    readonly property var powers: [0, 50, 150]
    readonly property string plug: plugs.includes(file.values.chargerPlug) ? file.values.chargerPlug : ""
    readonly property int power: powers.includes(file.values.chargerPower) ? file.values.chargerPower : 0
    // Whether Home and Work have been asked for (HomeWorkCard), once on all your computers
    readonly property bool known: file.known
    readonly property bool homeAsked: file.values.homeAsked === true
    // Whether where this computer is may be looked up with GeoClue (lib/here.py): undefined until the user has said
    readonly property var locate: typeof file.values.locate === "boolean" ? file.values.locate : undefined
    function setLocate(yes) { file.set({ locate: yes }) }
    function setHomeAsked() { if (!homeAsked) file.set({ homeAsked: true }) }
    function setPlug(p) { file.set({ chargerPlug: p || null }) }
    function setPower(kw) { file.set({ chargerPower: kw || null }) }
    function setMode(m) { file.set({ mode: m || null }) }
    function setUnits(u) { file.set({ units: u || null }) }
    NdSettings { id: file; area: "maps" }
}
