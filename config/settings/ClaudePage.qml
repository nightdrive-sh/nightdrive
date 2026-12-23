import Quickshell
import qs
import qs.prefs

// Claude: Nightdrive's tools in Claude Code, its accounts, Ask Claude and crash reports (the launcher's ClaudeAccessLevels,
// ClaudeAccountsLevels, AskClaudeSettingsLevels, BehaviourLevels). What it may do on this desktop is a view of its own
// (access/AccessView.qml). Claude writes still opens the launcher's levels
SettingsPage {
    id: page
    function read() { tools.read(); accounts.read(); crash.read() }
    ClaudeTools { id: tools }
    // The bar's icon for the account is there or gone at once, not at its next read
    ClaudeAccounts { id: accounts; onTurned: Quickshell.execDetached(["qs", "ipc", "call", "bar", "refreshModule", "claude2"]) }
    CrashPrefs { id: crash }

    function ask(part) { return { kind: "switch", on: AskClaudePrefs.shown(part), set: on => AskClaudePrefs.setShown(part, on) } }

    controls: ({
        "claude-access": { kind: "view", view: "access" },
        "claude-tools": { kind: "switch", on: tools.on, set: on => tools.set(on), off: tools.busy || !tools.claude,
            note: tools.server && !tools.claude ? "Claude Code isn’t installed" : tools.says || undefined },
        "claude-accounts": { kind: "page", text: accounts.list.length ? accounts.summary : "", note: accounts.error || undefined,
            rows: accounts.list.map(a => ({ id: a.name, name: a.name, glyph: a.off ? "bot-off" : "bot", on: !a.off, set: on => accounts.set(a.name, on),
                off: a.default || accounts.busy, note: accounts.says(a) })) },
        "crash-reports": { kind: "switch", on: crash.reports === "on", set: on => crash.set(on) },
        "ask-claude-recent": ask("recent"),
        "ask-claude-name": ask("label")
    })
}
