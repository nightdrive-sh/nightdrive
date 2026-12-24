import QtQuick
import Quickshell
import qs
import "../BatteryInfo.js" as Batt

// The machine's own battery: its charge and state (upower), its details (topbar/scripts/sysinfo battery), and Low Power
// Mode (hypr/scripts/low-power)
Scope {
    id: p
    property bool active: false            // it shows: read it every few seconds
    property var reported: null            // upower's { percent, state, timeText }, null: no battery, or not read yet
    property var detail: null
    property var low: null                 // { state, available, suggest }
    signal changing()                      // something that shows is about to change

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/low-power"
    // Plugged in to a charger that gives less than is used: why, or "". The battery drains then, though a Mac's still
    // says charging (#5854)
    readonly property string weak: Batt.weakCharger(detail)
    readonly property var charge: reported ? Batt.shownState(reported, detail) : null
    readonly property string stateText: charge ? Batt.stateText(charge.state) : ""
    readonly property string timeLeft: charge ? Batt.timeLeft(charge) : ""
    readonly property string glyph: !charge ? "battery-medium" : weak ? "battery-warning" : charge.state === "charging" ? "battery-charging"
                                  : charge.percent < 40 ? "battery-low" : charge.percent < 60 ? "battery-medium" : "battery-full"
    readonly property var details: Batt.details(detail)        // [{ icon, label, detail, danger }]
    readonly property bool lowAvailable: low !== null && low.available === true
    readonly property bool lowOn: low !== null && low.state === "on"
    readonly property bool suggest: low !== null && low.suggest === true

    function read() { chargeProc.read(); detailProc.read(); lowProc.read() }
    // launcher: Settings, for the rules that ask who (docs/signals.md)
    function setLow(on) { change({ state: on ? "on" : "off" }, [on ? "on" : "off", "--by", "launcher"]) }
    // Whether the 10 % warning offers it
    function setSuggest(on) { change({ suggest: on }, ["suggest", on ? "on" : "off"]) }
    function change(what, args) {
        lowProc.changed()
        changing()
        low = Object.assign({}, low, what)
        Quickshell.execDetached([script].concat(args))
    }

    function took(what, v) {
        if (JSON.stringify(v) === JSON.stringify(p[what])) return
        changing()
        p[what] = v
    }
    function json(text) { try { return JSON.parse(text) } catch (e) { return null } }
    Reading { id: chargeProc; script: Batt.SCRIPT; onFound: text => { const v = Batt.parse(text); p.took("reported", v.state === "" ? null : v) } }
    Reading { id: detailProc; command: [Quickshell.env("HOME") + "/.config/topbar/scripts/sysinfo", "battery"]; onFound: text => p.took("detail", p.json(text)) }
    Reading { id: lowProc; command: [p.script, "status", "--json"]; onFound: text => p.took("low", p.json(text)) }
    Timer { interval: 5000; repeat: true; running: p.active; onTriggered: { chargeProc.poll(); detailProc.poll(); lowProc.poll() } }
}
