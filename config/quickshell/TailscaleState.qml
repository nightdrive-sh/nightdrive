import QtQuick
import Quickshell
import "prefs/Lasting.js" as Lasting

// Tailscale as its menu (plugins/tailscale/TailscaleMenu.qml) and the launcher's Settings › Tailscale (TailscaleLevels)
// and Settings' window have it: on or off, this machine, one's own machines and other users', turning it on and off (#5832). Read only
// while `active`. A value is set only when it changed, and changing() comes first, as in WifiState: the launcher keeps
// its selection over the new rows, and the menu its open row.
Scope {
    id: s
    property bool active: true
    signal changing()

    property bool running: LastState.tailscale
    onRunningChanged: LastState.tailscale = running
    property bool needsLogin: false
    property bool seen: false        // read once: until then `running` is only the last known
    readonly property bool busy: runProc.running
    property string selfIp: ""
    property string selfName: ""
    property var peers: []           // this user's own machines, online first: [{ host, hostname, dns, ip, online, os }]
    property var others: []          // other users' machines (a shared tailnet), by owner: [{ owner, peers: [...] }]
    property string message: ""      // what failed, or what the login waits for
    readonly property string waiting: "Finish logging in in the browser"

    function put(found) {
        const keys = Object.keys(found).filter(k => JSON.stringify(found[k]) !== JSON.stringify(s[k]))
        if (keys.length === 0) return
        s.changing()
        for (const k of keys) s[k] = found[k]
    }
    function read() { statusProc.reread() }
    onActiveChanged: if (active) message = ""
    Timer { interval: 3000; repeat: true; running: s.active; triggeredOnStart: true; onTriggered: statusProc.running = true }

    // Not for a machine that needs a login: tailscale up would only wait for it
    function toggle() {
        if (runProc.running) return
        put({ message: "" })
        runProc.loggingIn = false
        runProc.script = Lasting.script(s.running ? "tailscale down" : "tailscale up")
        runProc.running = true
    }
    // Log in, as the launcher and Settings' window offer it. menu: the plugin's TailscaleMenu.qml ("": not installed), which
    // ./login is beside
    function logIn(menu) {
        if (!menu) put({ message: "Turn the Tailscale plugin on to log in here, or run tailscale up in a terminal" })
        else login(menu.replace(/[^/]*$/, "login"))
    }
    // The plugin's ./login: starts the login and opens its link in the browser
    function login(path) {
        if (runProc.running) return
        put({ message: "" })
        // The path in the environment, not quoted into the script: a ' in it would break the quoting
        runProc.environment = { LOGIN: path }
        runProc.loggingIn = true
        runProc.script = Lasting.script('"$LOGIN"')
        runProc.running = true
    }

    // The name from the admin console (MagicDNS), which reaches the machine, not the one its system has: they differ after
    // a rename, and an iPhone calls itself localhost
    function nameOf(p) { return (p.DNSName || "").split(".")[0] || p.HostName || "" }

    Sh {
        id: statusProc
        command: ["tailscale", "status", "--json"]
        onResult: text => {
            let j
            s.seen = true
            // User ids are 17 digits, past what a JS number holds: as strings, so the User table finds them
            try { j = JSON.parse(text.replace(/"UserID":\s*(\d+)/g, '"UserID":"$1"')) }
            catch (e) { s.put({ running: false, peers: [], others: [] }); return }
            const self = j.Self || {}, own = [], byOwner = {}
            for (const k in (j.Peer || {})) {
                const p = j.Peer[k]
                const peer = { host: s.nameOf(p), hostname: p.HostName || "", dns: p.DNSName || "",
                               ip: (p.TailscaleIPs || [""])[0], online: !!p.Online, os: p.OS || "" }
                if (!self.UserID || !p.UserID || p.UserID === self.UserID) { own.push(peer); continue }
                const u = (j.User || {})[p.UserID] || {}
                const owner = u.DisplayName || u.LoginName || "Another user"
                ;(byOwner[owner] = byOwner[owner] || []).push(peer)
            }
            const order = (a, b) => (b.online - a.online) || a.host.localeCompare(b.host)
            const found = {
                running: j.BackendState === "Running", needsLogin: j.BackendState === "NeedsLogin",
                selfIp: (self.TailscaleIPs || [""])[0], selfName: s.nameOf(self), peers: own.sort(order),
                others: Object.keys(byOwner).sort().map(o => ({ owner: o, peers: byOwner[o].sort(order) }))
            }
            if (found.running && s.message === s.waiting) found.message = ""
            s.put(found)
        }
    }
    Sh {
        id: runProc
        property bool loggingIn: false
        onResult: text => {
            if (runProc.exitCode !== 0)
                s.put({ message: /denied|operator/i.test(text) ? "Permission denied. Run once: sudo tailscale set --operator=$USER"
                                                               : text.trim().split("\n").pop() })
            else if (runProc.loggingIn) s.put({ message: s.waiting })
            statusProc.reread()   // a read under way may be from before it
        }
    }
}
