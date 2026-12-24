import Quickshell
import qs
import qs.prefs

// Claude: Nightdrive's tools in Claude Code, its accounts, Ask Claude and crash reports (the launcher's ClaudeAccessLevels,
// ClaudeAccountsLevels, AskClaudeSettingsLevels, BehaviourLevels), and Claude writes (ClaudeWriteLevels). What it may do on
// this desktop is a view of its own (access/AccessView.qml)
SettingsPage {
    id: page
    function read() { tools.read(); accounts.read(); crash.read(); writes.read() }
    ClaudeTools { id: tools }
    // The bar's icon for the account is there or gone at once, not at its next read
    ClaudeAccounts { id: accounts; onTurned: Quickshell.execDetached(["qs", "ipc", "call", "bar", "refreshModule", "claude2"]) }
    CrashPrefs { id: crash }
    ClaudeWritePrefs { id: writes }

    readonly property var instructions: writes.on.map(t => ({ id: "on:" + t, kind: "item", name: t, glyph: "check", section: "In use",
            remove: { question: "Remove this instruction?", detail: t, action: "Remove", run: () => writes.remove(t) } }))
        .concat([{ id: "add", kind: "text", name: "Add an instruction…", title: "Add an instruction", glyph: "plus", section: "In use", action: "Add",
                   hint: "Sent with every request, like “No exclamation marks.”", check: t => writes.refuses(t), save: t => writes.add(t),
                   note: writes.says("instructions") || undefined }],
                writes.examples.map(t => ({ id: "example:" + t, kind: "action", name: t, glyph: "plus", section: "Examples", run: () => writes.add(t) })),
                [{ id: "file", kind: "action", opens: true, name: "Open in text editor", glyph: "file-text", section: "File", run: () => writes.edit() }])
    readonly property var openApps: writes.openApps()
    readonly property var leftOut: writes.blocked.map(b => {
            const a = writes.appOf(b)
            return { id: "app:" + b, kind: "item", name: a.name, icon: a.icon, glyph: "app-window", note: a.name === b ? undefined : b,
                     remove: { question: "Let Claude write in " + a.name + " again?", action: "Let it back in", glyph: "check", run: () => writes.unblock(b) } }
        }).concat([{ id: "add", kind: "choice", name: "Add an open app…", glyph: "plus", text: openApps.length ? "" : "No other app is open", off: !openApps.length,
                     options: openApps.map(a => ({ id: a.id, name: a.name, icon: a.icon, glyph: "app-window" })), pick: id => writes.block(id),
                     note: writes.says("apps") || "Password managers and private windows are always left out" }])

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
        "ask-claude-name": ask("label"),
        "claude-writes-model": { kind: "choice", value: writes.model, pick: v => writes.setModel(v), note: writes.says("model") || undefined,
            options: writes.models.map(m => ({ id: m[0], name: m[1], detail: m[2] })) },
        "claude-writes-instructions": { kind: "page", text: writes.loaded ? writes.inUse : "", rows: instructions },
        "claude-writes-terminals": { kind: "switch", on: writes.terminals, set: on => writes.setTerminals(on), note: writes.says("terminals") || undefined },
        "claude-writes-apps": { kind: "page", text: writes.leftOut, rows: leftOut }
    })
}
