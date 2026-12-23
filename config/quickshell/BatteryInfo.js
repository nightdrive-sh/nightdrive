.pragma library
// The machine's own battery, for the top bar's BatteryMenu and the launcher's DisplayLevels (Settings › Battery).

// upower's words for it; found as in topbar/scripts/status (MacBook: macsmc-battery; Bluetooth devices skipped)
var SCRIPT = 'for d in "${NIGHTDRIVE_SYS_CLASS:-/sys/class}"/power_supply/*; do [ "$(cat "$d/type")" = Battery ] && [ "$(cat "$d/scope" 2>/dev/null)" != Device ] &&\n' +
             ' { upower -i "/org/freedesktop/UPower/devices/battery_$(basename "$d" | tr - _)"; break; }; done'

// SCRIPT's output → { percent, state, timeText }; state is "" without a battery
function parse(text) {
    const g = re => { const r = text.match(re); return r ? r[1].trim() : "" }
    const time = re => {
        const r = text.match(re)
        if (!r) return ""
        const min = Math.round(parseFloat(r[1].replace(",", ".")) * (/hour/.test(r[2]) ? 60 : /second/.test(r[2]) ? 1 / 60 : 1))
        const h = Math.floor(min / 60)
        return h > 0 ? h + " h " + (min % 60) + " min" : min + " min"
    }
    const state = g(/state:\s*(\S+)/)
    return { percent: parseInt(g(/percentage:\s*(\d+)/)) || 0, state: state,
             timeText: state === "discharging" ? time(/time to empty:\s*([\d.,]+)\s*(\w+)/)
                     : state === "charging" ? time(/time to full:\s*([\d.,]+)\s*(\w+)/) : "" }
}
function stateText(state) {
    return { discharging: "Discharging", charging: "Charging", "fully-charged": "Fully charged", "pending-charge": "Not charging" }[state] || state
}
// Plugged in to a charger that gives less than is used (topbar/scripts/charger.py, in `sysinfo battery`): its line, or ""
function weakCharger(b) { return b && b.charger && b.charger.weak ? b.charger.text : "" }
// The state as shown: with such a charger it drains, though a Mac's still says charging
function shownState(now, b) { return weakCharger(b) !== "" && now.state === "charging" ? { percent: now.percent, state: "discharging", timeText: "" } : now }
// "4 h 30 min remaining", "20 min until full", or ""
function timeLeft(b) { return b.timeText === "" ? "" : b.timeText + (b.state === "charging" ? " until full" : " remaining") }

// `sysinfo battery`'s JSON → the details' rows [{ icon, label, detail, danger }], those it has something to say of
function details(b) {
    return !b ? [] : [
        { icon: "zap", label: "Power", detail: b.watts > 0 ? b.watts + " W" : "" },
        { icon: "thermometer", label: "Temperature", detail: b.temp !== null ? b.temp + " °C" : "", danger: b.temp >= 45 },
        { icon: "heart-pulse", label: "Health", detail: b.health !== null ? b.health + "% · " + b.fullWh + " / " + b.designWh + " Wh" : "" },
        { icon: "repeat", label: "Cycles", detail: b.cycles !== null ? String(b.cycles) : "" },
        { icon: "activity", label: "Voltage", detail: b.volts !== null ? b.volts.toFixed(2) + " V" : "" },
        { icon: "calendar", label: "Manufactured", detail: b.made }
    ].filter(r => r.detail !== "")
}
