import QtQuick
import Quickshell
import qs.prefs
import "Nmcli.js" as Nmcli
import "prefs/Lasting.js" as Lasting

// Wi-Fi as the top bar's WifiMenu, the launcher's Settings › Wi-Fi (WifiLevels) and Settings' window all have it: the
// radio, the networks, connecting and forgetting, the link, the public address and the rate. Read only while `active`. Uses nmcli
// (Quickshell's Networking module returns no data on this machine) and hypr/scripts/wifi-saved, wifi-info.
// A value is set only when it changed, and changing() comes first: the launcher builds its rows anew from it and keeps its
// selection over that. (A Repeater needs neither: the same plain data leaves its rows as they are.)
Scope {
    id: s
    property bool active: true
    // The cable counts too: with one plugged in, the traffic, the rate and the public address are its (WifiMenu)
    property bool wired: false
    signal changing()
    signal passwordNeeded(string ssid)
    signal turned()                  // the radio or the saved networks changed here: the bar's icon can be read again

    property bool on: LastState.wifi
    onOnChanged: LastState.wifi = on
    property bool seen: false        // the radio was read: until then `on` is only the last known
    property var nets: []            // [{ ssid, signal, secure, active, known }] (Nmcli.networks)
    property var known: ({})
    property string connecting: ""   // the network being connected, disconnected or forgotten
    property string askFor: ""       // the network whose password is being asked for
    property string message: ""      // what failed
    property string failed: ""       // … and the network it was about
    readonly property var activeNet: nets.find(n => n.active) || null
    readonly property string activeSsid: activeNet ? activeNet.ssid : ""

    // The connection the traffic goes out on (hypr/scripts/net-primary): with a cable plugged in, the cable, and Wi-Fi
    // stays connected as a standby (NetworkManager's route metrics, as in macOS's service order)
    property var primary: ({})
    readonly property bool onCable: primary.type === "ethernet"
    readonly property string route: onCable ? primary.dev : activeSsid   // what the public address and the rate depend on

    // What one read found, together: a changing() for each value would have the launcher keep the selection the first one's
    // new rows had already lost
    function put(found) {
        const keys = Object.keys(found).filter(k => JSON.stringify(found[k]) !== JSON.stringify(s[k]))
        if (keys.length === 0) return
        s.changing()
        for (const k of keys) s[k] = found[k]
    }
    function sigIcon(v) { return v >= 75 ? "wifi" : v >= 50 ? "wifi-high" : v >= 25 ? "wifi-low" : "wifi-zero" }
    // After a change: a read under way may be from before it
    function reread() { radioProc.reread(); knownProc.reread() }
    function refresh() { radioProc.running = true; knownProc.running = true; if (s.wired) primaryProc.running = true }
    function rescan() { Quickshell.execDetached(["nmcli", "device", "wifi", "rescan"]) }
    // As it is shown: everything read at once
    function open() { message = ""; refresh(); rescan(); if (route !== "") ipProc.running = true }
    onActiveChanged: if (!active) lastDev = ""   // the next rate isn't the average since now
    Timer { interval: 3000; repeat: true; running: s.active; onTriggered: s.refresh() }
    Timer { interval: 10000; repeat: true; running: s.active; onTriggered: s.rescan() }

    function toggle() {
        on = !on
        message = ""
        turnProc.write(["timeout", "10", "nmcli", "radio", "wifi", on ? "on" : "off"])
        if (!on) nets = []
    }
    Writes {
        id: turnProc
        name: "wifi-radio"
        onWritten: (job, text, code) => {
            if (code !== 0) { s.failed = ""; s.message = Nmcli.error(text) }
            if (!busy) { s.turned(); s.reread() }
        }
    }
    // A click on a network: disconnects the one in use, asks for a new secured one's password, connects the others
    function activate(n) {
        if (!n || connecting !== "") return
        if (n.active) disconnect(n.ssid)
        else if (n.secure && !n.known) passwordNeeded(n.ssid)
        else connectTo(n.ssid, "")
    }
    function connectTo(ssid, password) { message = ""; start(connectProc, ssid, password) }
    function disconnect(ssid) { start(disconnectProc, ssid) }
    // Deletes the saved connection(s) of the network (its password too), which also disconnects
    function forget(ssid) { start(forgetProc, ssid) }
    function start(proc, ssid, password) {
        connecting = ssid
        failed = ""
        proc.environment = { "SSID": ssid, "PW": password || "" }
        proc.running = true
    }
    function ended(proc, text) {
        s.changing()
        failed = proc.exitCode === 0 ? "" : connecting
        connecting = ""
        message = proc.exitCode === 0 ? "" : Nmcli.error(text)   // a failure used to say nothing (#4754)
        reread()
    }

    Sh {
        id: primaryProc
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/net-primary"]
        onResult: text => { try { s.put({ primary: JSON.parse(text) }) } catch (e) {} }
    }
    Sh {
        id: radioProc
        command: ["nmcli", "radio", "wifi"]
        // Not one from before a switch just turned here
        onResult: text => { if (!turnProc.busy) { s.put({ on: text.trim() === "enabled" }); s.seen = true } }
    }
    Sh {
        id: knownProc
        // By the SSID stored in each profile, not its name ("Home 1"), which listProc's SSIDs would miss (#4754). listProc
        // runs after it: started together, the list came first and marked a saved network new, so its password was
        // asked and a duplicate profile added (#5473)
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/wifi-saved", "ssids"]
        onResult: text => {
            const set = {}
            for (const line of text.split("\n")) if (line !== "") set[line] = true
            s.known = set
            listProc.reread()
        }
    }
    Sh {
        id: listProc
        command: ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no"]
        onResult: text => s.put({ nets: s.on ? Nmcli.networks(text, s.known) : [] })
    }
    Sh {
        id: connectProc
        // wifi-saved uses the network's saved profile if it has one, its password updated, rather than adding "X 2"
        // (#5473). The password reaches it on stdin, never as an argument: any user can read a process's argv in /proc
        // (#1740). The errors shown come on stderr.
        script: Lasting.script('if [ -n "$PW" ]; then printf "%s\\n" "$PW" | "$HOME/.config/hypr/scripts/wifi-saved" connect "$SSID" --password; else "$HOME/.config/hypr/scripts/wifi-saved" connect "$SSID"; fi')
        onResult: text => { s.ended(connectProc, text); if (connectProc.exitCode === 0) s.askFor = "" }
    }
    Sh {
        id: disconnectProc
        // By the active profile's UUID: its name can differ from the SSID (#4754)
        script: Lasting.script('"$HOME/.config/hypr/scripts/wifi-saved" disconnect "$SSID" 2>&1 >/dev/null')
        onResult: text => s.ended(disconnectProc, text)
    }
    Sh {
        id: forgetProc   // by the SSID stored in each profile: a profile's name can differ from it ("Home 1")
        script: Lasting.script('"$HOME/.config/hypr/scripts/wifi-saved" forget "$SSID" 2>&1 >/dev/null')
        onResult: text => { s.ended(forgetProc, text); s.turned() }
    }

    // ---- The public address (external service: api.ipify.org): as it is shown, every minute and when the route changes ----
    property string publicIp: ""
    property bool ipFailed: false
    onRouteChanged: { publicIp = ""; ipFailed = false; lastDev = ""; if (route !== "" && active) ipProc.running = true }
    Timer { interval: 60000; repeat: true; running: s.active && s.route !== ""; onTriggered: ipProc.running = true }
    Sh {
        id: ipProc
        script: 'curl -s --max-time 5 https://api.ipify.org'
        onResult: text => {
            const ip = text.replace(/\s+/g, "")
            if (ipProc.exitCode === 0 && /^[0-9a-fA-F:.]{3,45}$/.test(ip)) { s.put({ publicIp: ip, ipFailed: false }) }
            else if (s.publicIp === "") s.put({ ipFailed: true })
        }
    }

    // ---- The link (hypr/scripts/wifi-info): band, standard, link rate, addresses, security; every 5 s ----
    property var link: ({})          // without the ping, which changes every time
    property real ping: -1           // ms to the router, -1 = no answer
    // "…" until the first reading: the rows are there from the start, so the list keeps its size
    readonly property string linkLine: [link.band, link.gen, link.rate].filter(x => x).join(" · ") || "…"
    readonly property string localLine: [link.ip, ping < 0 ? "" : ping < 1 ? "<1 ms" : Math.round(ping) + " ms"].filter(x => x).join(" · ") || "…"
    Timer { interval: 5000; repeat: true; running: s.active && s.activeSsid !== ""; triggeredOnStart: true; onTriggered: linkProc.running = true }
    Sh {
        id: linkProc
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/wifi-info"]
        onResult: text => {
            let v
            try { v = JSON.parse(text) } catch (e) { return }
            s.ping = v.ping === null || v.ping === undefined ? -1 : v.ping
            delete v.ping
            s.put({ link: v })
        }
    }

    // ---- Live throughput: the byte counters of the interface in use (the cable's or Wi-Fi's), every second ----
    property real rxRate: 0          // bytes a second
    property real txRate: 0
    property real lastRx: 0
    property real lastTx: 0
    property real lastT: 0
    property string lastDev: ""
    function fmtRate(b) {
        const bits = b * 8
        return bits >= 1e9 ? (bits / 1e9).toFixed(2) + " Gb/s" : bits >= 1e6 ? (bits / 1e6).toFixed(1) + " Mb/s"
             : bits >= 1e3 ? Math.round(bits / 1e3) + " kb/s" : Math.round(bits) + " b/s"
    }
    Timer {
        interval: 1000; repeat: true; running: s.active && s.route !== ""; triggeredOnStart: true
        onTriggered: { rateProc.environment = { "DEV": s.onCable ? s.primary.dev : "" }; rateProc.running = true }
    }
    Sh {
        id: rateProc
        script: 'if [ -n "$DEV" ]; then i=/sys/class/net/$DEV; else for d in /sys/class/net/*/wireless; do i=${d%/wireless}; break; done; fi
[ -n "$i" ] && echo "$(cat $i/statistics/rx_bytes) $(cat $i/statistics/tx_bytes) ${i##*/}"'
        onResult: text => {
            const w = text.trim().split(/\s+/), rx = Number(w[0]), tx = Number(w[1]), now = Date.now()
            if (w.length < 3 || isNaN(rx)) return
            // Another interface (the cable plugged in or out) starts its counters from scratch, not as a jump from the old one's
            const dt = w[2] === s.lastDev ? (now - s.lastT) / 1000 : 0
            s.rxRate = dt > 0 ? Math.max(0, (rx - s.lastRx) / dt) : 0
            s.txRate = dt > 0 ? Math.max(0, (tx - s.lastTx) / dt) : 0
            s.lastRx = rx; s.lastTx = tx; s.lastT = now; s.lastDev = w[2]
        }
    }
}
