import QtQuick
import Quickshell

// The launcher's Settings › Tailscale: the Tailscale plugin's menu (plugins/tailscale/TailscaleMenu.qml) as launcher rows,
// so the launcher doesn't hand over to it; both read TailscaleState.qml. Launcher.qml asks it like its other Levels files
// (levels, titles, parents, items, activate, footer, entered). The machines are read only while the level is open.
// Split from SystemLevels.qml (#1937).
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["tailscale"]
    readonly property var titles: ({ tailscale: "Settings › Tailscale" })
    readonly property var parents: ({ tailscale: "settings" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string copied: launcher ? launcher.rowCopy.copied : ""   // a row just copied says so (RowCopy)

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }   // a refresh rebuilds the rows: keep the selected one

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "tslogin" || (cur.key === "tailscale" && ts.needsLogin && !ts.running)) return "Enter: log in"
        if (cur.kind === "systoggle") return "Enter: on/off"
        if (cur.kind === "tsmachine") return "Enter: copy IP address  ·  Cmd+C: copy"
        return ""
    }
    function opened() {}
    function entered(level) {}
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "tailscale") return { all: tsRows().map(row) }
        return []
    }

    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "systoggle" && it.key === "tailscale") {
            sel()
            if (ts.needsLogin && !ts.running) tsLogin()   // tailscale up would only wait for the login
            else ts.toggle()
            return true
        }
        if (it.kind === "tslogin") { sel(); tsLogin(); return true }
        if (it.kind === "tsmachine") { launcher.rowCopy.copyText(it.ip); return true }
        return false
    }

    // ================= Tailscale (TailscaleState.qml, as TailscaleMenu) =================
    TailscaleState {
        id: ts
        active: s.shown && s.level === "tailscale"
        onChanging: s.sel()
    }
    function machine(p) {
        return { kind: "tsmachine", name: p.host, ip: p.ip, copy: p.ip, dimmed: !p.online,
                 extra: p.ip + " " + p.os + " " + p.hostname,   // its own name finds it too
                 glyph: /mac|ios/i.test(p.os) ? "laptop" : /android/i.test(p.os) ? "smartphone" : "server",
                 summary: copied === p.ip ? "copied" : p.ip }
    }
    function tsRows() {
        const r = [{ kind: "systoggle", key: "tailscale", name: "Tailscale", glyph: ts.running ? "shield-check" : "shield-off", switchOn: ts.running }]
        if (ts.needsLogin && !ts.running)
            r.push({ kind: "tslogin", name: "Log in", glyph: "log-in", summary: "opens the link in the browser" })
        if (ts.message !== "") r.push({ kind: "hint", name: ts.message })
        if (!ts.running) return r
        if (ts.selfIp !== "") r.push({ kind: "header", name: "This machine" },
                                  { kind: "tsmachine", name: ts.selfName, ip: ts.selfIp, copy: ts.selfIp, glyph: "laptop-minimal-check", summary: copied === ts.selfIp ? "copied" : ts.selfIp })
        for (const online of [true, false]) {
            const list = ts.peers.filter(p => p.online === online)
            if (list.length === 0) continue
            r.push({ kind: "header", name: online ? "Online" : "Offline" })
            r.push(...list.map(machine))
        }
        for (const o of ts.others) r.push({ kind: "header", name: o.owner }, ...o.peers.map(machine))
        r.push({ kind: "header", name: "More" })
        r.push({ kind: "action", name: "Admin console", glyph: "external-link", cmd: ["xdg-open", "https://login.tailscale.com/admin/machines"] })
        return r
    }
    // Logging in: the plugin's ./login; the rows follow tailscale status until it's done
    function tsLogin() {
        const menu = TopBar.plugin.menus.tailscale || ""
        if (menu === "") ts.message = "Turn the Tailscale plugin on to log in here, or run tailscale up in a terminal"
        else ts.login(menu.replace(/[^/]*$/, "login"))
    }
}
