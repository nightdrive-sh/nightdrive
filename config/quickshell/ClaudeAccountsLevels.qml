import QtQuick
import qs.prefs

// The launcher's Settings › Claude › Accounts (#5230): each Claude Code account on this computer (claude-accounts), on
// or off. One turned off (e.g. while its subscription has lapsed) has no bar icon, isn't offered where an account is
// chosen and isn't counted in usage; its sign-in and sessions stay. The default (~/.claude) is always on. Settings
// shows its row only with more than one account. The choice is `nightdrive claude accounts off|on NAME`'s (the shared
// settings' claude-accounts.json), run by prefs/ClaudeAccounts.qml, which Settings' Claude page uses too.
Item {
    id: w
    property var launcher: null

    readonly property var levels: ["claudeaccounts"]
    readonly property var titles: ({ claudeaccounts: "Settings › Claude › Accounts" })
    readonly property var parents: ({ claudeaccounts: "settings" })

    ClaudeAccounts {
        id: accounts
        onChanging: if (w.launcher && w.levels.indexOf(w.launcher.level) >= 0) w.launcher.keepSelection()
        // The bar's claude2 icon and the menus' accounts now, not at their next read
        onTurned: { Claude.refreshAccounts(); TopBar.refresh("claude2") }
    }
    // Settings' row: shown with more than one account, saying which are off
    readonly property var settingsItems: accounts.list.length > 1
        ? [{ kind: "nav", name: "Accounts", glyph: "users", target: "claudeaccounts", extra: "claude accounts subscription off on",
             summary: accounts.summary }] : []

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "caccount") return cur.isDefault ? "The default account is always on" : "Enter: on/off"
        return ""
    }
    function opened() {}
    function entered(level) {
        if (level === "settings" || level === "claudeaccounts") accounts.read()
    }

    function items(level, q) {
        const l = launcher
        if (level !== "claudeaccounts") return []
        if (!accounts.list.length) return l.hint("Loading…")
        const rows = accounts.list.map(a => ({ kind: "caccount", value: a.name, isDefault: a.default, name: a.name, glyph: a.off ? "bot-off" : "bot",
                     switchOn: !a.off, switchBusy: accounts.busyName === a.name, sub: accounts.about(a) }))
        return rows.concat(accounts.error ? [{ kind: "note", name: accounts.error }] : [],
                           [{ kind: "note", name: "Off is for now: its sign-in and history stay (nightdrive claude accounts on/off)" }])
    }

    function activate(it) {
        const l = launcher
        if (it.kind !== "caccount") return false
        if (it.isDefault || accounts.busy) { l.shakeNow(); return true }
        l.keepSelection()
        accounts.set(it.value, !it.switchOn)
        return true
    }
}
