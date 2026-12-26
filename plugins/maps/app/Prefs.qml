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
    // The user's own electric car (CarPanel): { name, usable (kWh), use (kWh/100 km), plug, dc, ac (kW, 0: not known) }, or null
    // when none is given or its numbers can't be used. lib/car.py reads the same
    readonly property var carPlugs: ["ccs", "chademo", "type2"]
    readonly property var car: {
        const c = file.values.car
        if (!c || !within(c.usable, 1, 500) || !within(c.use, 1, 200)) return null
        return { name: typeof c.name === "string" && c.name ? c.name : "Your car", usable: c.usable, use: c.use, plug: carPlugs.includes(c.plug) ? c.plug : "ccs",
                 dc: within(c.dc, 0, 5000) ? c.dc : 0, ac: within(c.ac, 0, 5000) ? c.ac : 0 }
    }
    // The charge a route starts with, in per cent, and what the winter adds to the consumption while it is on
    readonly property int carStart: within(file.values.carStart, 1, 100) ? file.values.carStart : 80
    readonly property int carWinter: within(file.values.carWinter, 0, 200) ? file.values.carWinter : 25
    readonly property bool winter: file.values.carWinterOn === true
    // The least charge the user wants left, at a charger on the way and on arrival: a route that leaves less gets charging stops proposed
    readonly property int carLeastStop: within(file.values.carLeastStop, 0, 50) ? Math.round(file.values.carLeastStop) : 10
    readonly property int carLeastEnd: within(file.values.carLeastEnd, 0, 90) ? Math.round(file.values.carLeastEnd) : 10
    // All of it as the settings have it, for lib/car.py's read
    readonly property var carValues: ({ car: car, carStart: carStart, carWinter: carWinter, carWinterOn: winter, carLeastStop: carLeastStop, carLeastEnd: carLeastEnd })
    function within(v, least, most) { return typeof v === "number" && isFinite(v) && v >= least && v <= most }
    function setCar(car) { file.set({ car: car }) }         // null: none
    // What CarPanel changes, as it is now, and back to it (Undo)
    function carKept() {
        const own = k => file.values[k] === undefined ? null : file.values[k]
        return { car: file.values.car || null, carWinter: own("carWinter"), carWinterOn: file.values.carWinterOn || null, carLeastStop: own("carLeastStop"), carLeastEnd: own("carLeastEnd") }
    }
    function putCar(kept) { file.set(kept) }
    function setCarStart(percent) { file.set({ carStart: Math.max(5, Math.min(100, percent)) }) }
    function setWinter(on, percent) { file.set(Object.assign({ carWinterOn: on || null }, percent === undefined ? {} : { carWinter: percent })) }
    function setLeast(atStop, atEnd) { file.set({ carLeastStop: atStop, carLeastEnd: atEnd }) }
    function setLocate(yes) { file.set({ locate: yes }) }
    function setHomeAsked() { if (!homeAsked) file.set({ homeAsked: true }) }
    function setPlug(p) { file.set({ chargerPlug: p || null }) }
    function setPower(kw) { file.set({ chargerPower: kw || null }) }
    function setMode(m) { file.set({ mode: m || null }) }
    function setUnits(u) { file.set({ units: u || null }) }
    NdSettings { id: file; area: "maps" }
}
