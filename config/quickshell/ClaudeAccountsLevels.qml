import QtQuick
import Quickshell

// The launcher's Settings › Claude › Accounts (#5230): each Claude Code account on this computer (claude-accounts), on
// or off. One turned off (e.g. while its subscription has lapsed) has no bar icon, isn't offered where an account is
// chosen and isn't counted in usage; its sign-in and sessions stay. The default (~/.claude) is always on. Settings
// shows its row only with more than one account. The choice is `nightdrive claude accounts off|on NAME`'s (the shared
// settings' claude-accounts.json): this only runs it, and reads the list back.
Item {
    id: w
    property var launcher: null

    readonly property string nd: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property var levels: ["claudeaccounts"]
    readonly property var titles: ({ claudeaccounts: "Settings › Claude › Accounts" })
    readonly property var parents: ({ claudeaccounts: "settings" })

    // claude-accounts --all --json: [{ name, dir, default, signedIn, plan, off }], the default first
    property var list: []
    property string error: ""                   // what the last on/off said when it failed
    readonly property var offNames: list.filter(a => a.off).map(a => a.name)
    // Settings' row: shown with more than one account, saying which are off
    readonly property var settingsItems: list.length > 1
        ? [{ kind: "nav", name: "Accounts", glyph: "users", target: "claudeaccounts", extra: "claude accounts subscription off on",
             summary: offNames.length ? offNames.join(", ") + " off" : list.length + " on" }] : []

    Sh {
        id: listProc
        command: [Quickshell.env("HOME") + "/.config/topbar/scripts/claude-accounts", "--all", "--json"]
        onResult: text => {
            let v = null
            try { v = JSON.parse(text) } catch (e) { return }
            if (w.launcher && w.levels.indexOf(w.launcher.level) >= 0) w.launcher.keepSelection()
            if (JSON.stringify(v) !== JSON.stringify(w.list)) w.list = v || []
        }
    }
    function reread() { listProc.reread() }

    // One switch at a time: a second press while it runs shakes
    Sh {
        id: setProc
        property string name: ""                // the account it turns on or off
        onResult: text => {
            w.error = setProc.exitCode === 0 ? "" : text.trim() || "It didn't change"
            w.reread()
            // The bar's claude2 icon and the menus' accounts now, not at their next read
            Claude.refreshAccounts()
            TopBar.refresh("claude2")
        }
    }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "caccount") return cur.isDefault ? "The default account is always on" : "Enter: on/off"
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "settings" || level === "claudeaccounts") reread()
    }

    function planName(p) { return p ? p.charAt(0).toUpperCase() + p.slice(1) : "" }

    function items(level, q) {
        const l = launcher
        if (level !== "claudeaccounts") return []
        if (!list.length) return l.hint("Loading…")
        const rows = list.map(a => {
            const busy = setProc.running && setProc.name === a.name
            return { kind: "caccount", value: a.name, isDefault: a.default, name: a.name, glyph: a.off ? "bot-off" : "bot",
                     switchOn: !a.off, switchBusy: busy,
                     sub: a.default ? "The default (~/.claude): always on"
                        : a.off ? "Off: no bar icon, not offered for new sessions; its sessions stay"
                        : [planName(a.plan), a.signedIn ? "" : "not signed in"].filter(t => t).join(" · ") || a.dir }
        })
        return rows.concat(error ? [{ kind: "note", name: error }] : [],
                           [{ kind: "note", name: "Off is for now: its sign-in and history stay (nightdrive claude accounts on/off)" }])
    }

    function activate(it) {
        const l = launcher
        if (it.kind !== "caccount") return false
        if (it.isDefault || setProc.running) { l.shakeNow(); return true }
        l.keepSelection()
        setProc.name = it.value
        // A name is letters, digits, - and _ (claude-accounts' clean()): safe in the script as it is
        setProc.script = '"$HOME/.local/bin/nightdrive" claude accounts ' + (it.switchOn ? "off " : "on ") + it.value
        setProc.running = true
        return true
    }
}
