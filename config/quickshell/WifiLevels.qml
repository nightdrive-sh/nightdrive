import QtQuick
import Quickshell

// The launcher's Settings › Wi-Fi and its password page: the top bar's WifiMenu as launcher rows, so the launcher doesn't
// hand over to the menu. Launcher.qml asks it like its other Levels files (levels, titles, parents, items, activate, footer,
// entered), and for liveText: the rate and the ping change every second, so they are bound in their rows instead of
// rebuilding the list. The networks are read only while one of its levels is open. Split from SystemLevels.qml (#1937).
Item {
    id: s
    property var launcher: null

    readonly property var inputs: ["wifipw"]   // text fields: ⌘⇧V pastes into them (ClipPicker)
    readonly property var levels: ["wifi", "wifipw"]
    readonly property var titles: ({ wifi: "Settings › Wi-Fi", wifipw: "Wi-Fi › Password" })
    readonly property var parents: ({ wifi: "settings", wifipw: "wifi" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string copied: launcher ? launcher.rowCopy.copied : ""   // a row just copied says so (RowCopy)

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "systoggle") return "Enter: on/off"
        if (cur.kind === "wifinet") return cur.active ? "" : "Enter: connect"
        if (cur.kind === "wifireset") return stuckWatch.resetting ? "" : "Enter: reset (asks for your password)"
        if (cur.copy !== undefined) return "Enter: copy  ·  Cmd+C: copy"
        if (level === "wifipw") return query !== "" ? "Enter: connect  ·  Esc: back" : ""
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "wifi") wifi.open()
    }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "wifi") return { all: wifiRows().map(row) }
        if (level === "wifipw") return [{ kind: "wificonnect", name: "Connect to “" + wifi.askFor + "”", glyph: "lock",
                                          summary: launcher.query === "" ? "type the password" : undefined, dimmed: launcher.query === "" }]
        return []
    }

    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "systoggle" && it.key === "wifi") {
            sel()
            wifi.toggle()
            return true
        }
        if (it.kind === "wifinet") { sel(); wifi.activate(it.net); return true }
        if (it.kind === "wifireset") { sel(); stuckWatch.reset(); return true }
        if (it.kind === "wifidisconnect") { sel(); wifi.activate(wifi.activeNet); return true }
        if (it.kind === "wififorget") {
            if (!arm(it.armKey)) return true
            wifi.forget(wifi.activeSsid)
            return true
        }
        if (it.kind === "wificonnect") {
            if (launcher.query === "") { launcher.shakeNow(); return true }
            wifi.connectTo(wifi.askFor, launcher.query)
            launcher.go("wifi")
            return true
        }
        return false
    }
    // Rows that need a second Enter (the launcher shows the armHint while armed); true = confirmed
    function arm(key) {
        if (launcher.armed !== key) { launcher.armed = key; disarmTimer.restart(); return false }
        launcher.armed = ""
        return true
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (s.launcher) s.launcher.armed = "" }

    // Values that change every second are bound in the row (the launcher asks with the row's `live` key), not baked into
    // the rows: rebuilding the rows every second made the list jump while moving in it
    function liveText(key) {
        if (key === "wifirate") return "↓ " + wifi.fmtRate(wifi.rxRate) + "   ↑ " + wifi.fmtRate(wifi.txRate)
        if (key === "wifilocal") return wifi.link.ip && copied === wifi.link.ip ? "copied" : wifi.localLine
        return undefined   // not one of ours: Launcher.qml asks the next file
    }

    // ================= Wi-Fi (WifiState.qml, as WifiMenu) =================
    WifiState {
        id: wifi
        active: s.shown && s.level === "wifi"
        onChanging: s.sel()
        onTurned: TopBar.refresh("wifi")
        onPasswordNeeded: ssid => { askFor = ssid; s.launcher.go("wifipw") }
    }
    function wifiRows() {
        const r = [{ kind: "systoggle", key: "wifi", name: "Wi-Fi", glyph: wifi.on ? "wifi" : "wifi-off", switchOn: wifi.on }]
        if (!wifi.on) return r
        // The firmware stopped answering (#5472): the toggle above can't bring it back, a reset can
        if (stuckWatch.stuck)
            r.push({ kind: "wifireset", name: "Reset Wi-Fi", glyph: "rotate-ccw",
                     summary: stuckWatch.resetting ? "resetting…" : "the chip stopped answering" })
        const a = wifi.activeNet, ip = wifi.publicIp
        if (a) {
            r.push({ kind: "header", name: "Connected" },
                   { kind: "stat", name: a.ssid, glyph: wifi.sigIcon(a.signal), live: "wifirate" },
                   { kind: "stat", name: "Public IP", glyph: "globe", copy: ip || undefined,
                     summary: ip !== "" && copied === ip ? "copied" : ip || (wifi.ipFailed ? "unavailable" : "…") })
        }
        // The link (hypr/scripts/wifi-info): the same two lines as the menu, then the details the menu leaves out
        const L = wifi.link
        const line = xs => xs.filter(x => x).join(" · ")
        // All rows from the start ("…" until the first reading), so the list doesn't grow under the selection
        if (a) r.push({ kind: "stat", name: "Local IP", glyph: "router", copy: L.ip || undefined, live: "wifilocal" },
                       { kind: "stat", name: "Connection", glyph: "radio-tower", summary: wifi.linkLine },
                       { kind: "stat", name: "Security", glyph: "lock", summary: L.band === undefined ? "…" : L.sec || "none" },
                       { kind: "stat", name: "Signal", glyph: "signal", summary: line([L.dbm !== null && L.dbm !== undefined ? L.dbm + " dBm" : "", L.width]) || "…" },
                       { kind: "stat", name: "Router", glyph: "house-wifi", copy: L.gw || undefined,
                         summary: copied !== "" && copied === L.gw ? "copied" : line([L.gw, L.bssid]) || "…" },
                       { kind: "stat", name: "DNS", glyph: "server", summary: L.band === undefined ? "…" : (L.dns || "").replace(/,/g, ", ") || "—" })
        if (a) {
            r.push({ kind: "header", name: "Actions" },   // apart from the statistics above
                   { kind: "wifidisconnect", name: "Disconnect", glyph: "unplug", summary: wifi.connecting === a.ssid ? "…" : undefined },
                   { kind: "wififorget", name: "Forget network", glyph: "trash-2", armKey: "forget:" + a.ssid,
                     armHint: "Enter again: forget, password too" })
        }
        const others = wifi.nets.filter(n => !n.active)
        r.push({ kind: "header", name: a ? "Other networks" : "Networks" })
        if (others.length === 0 && !stuckWatch.stuck) r.push({ kind: "hint", name: "Searching for networks…" })   // a wedged chip finds none
        for (const n of others)
            r.push({ kind: "wifinet", name: n.ssid, glyph: wifi.sigIcon(n.signal), net: n, active: false,
                     summary: wifi.connecting === n.ssid ? "connecting…" : n.known ? "saved" : undefined,
                     trailGlyph: wifi.connecting !== n.ssid && !n.known && n.secure ? "lock" : undefined })
        if (wifi.message !== "") r.push({ kind: "hint", name: wifi.message })
        r.push({ kind: "header", name: "More" })
        r.push({ kind: "action", name: "Network settings…", glyph: "settings", cmd: ["nm-connection-editor"], extra: "advanced ip dns vpn" })
        return r
    }
    WifiStuck {
        id: stuckWatch
        watching: wifi.active && wifi.on && wifi.activeNet === null   // a chip left without its driver too: no network then
        onStuckChanged: s.sel()        // its row comes or goes: keep the selection on its row
        onResettingChanged: s.sel()
    }
}
