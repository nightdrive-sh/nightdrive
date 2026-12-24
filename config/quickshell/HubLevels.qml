import QtQuick
import Quickshell
import qs.prefs

// The launcher's Settings › Hub (docs/hub.md): which Hub, whether the sync works, what each app's last sync did, a sync
// now, and the settings' own sync under it (docs/sync.md). What it reads, does and says is prefs/HubPrefs.qml's and
// SyncPrefs.qml's, which the Settings window uses too. Set up, Join and a conflict's choice open in a terminal, which asks.
// Launcher.qml asks it like its other Levels files. Modelled on CompanionLevels.
Item {
    id: s
    property var launcher: null

    readonly property var levels: ["hub"]
    readonly property var titles: ({ hub: "Settings › Hub" })
    readonly property var parents: ({ hub: "settings" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool shown: launcher !== null && launcher.open && levels.indexOf(level) >= 0
    readonly property string copied: launcher ? launcher.rowCopy.copied : ""
    readonly property string bin: Quickshell.env("HOME") + "/.local/bin/nightdrive"

    readonly property string summary: hub.summary       // the Settings row's
    HubPrefs { id: hub; active: s.shown; onChanging: s.sel() }
    SyncPrefs { id: sync; active: s.shown; onChanging: s.sel() }

    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "hint" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function sel() { if (launcher) launcher.keepSelection() }
    // A word for the terminal's bash -c script, single-quoted: the URL comes from the config file, not from code
    function quote(w) { return "'" + String(w).replace(/'/g, "'\\''") + "'" }

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "hubsync") return hub.syncing ? "" : "Enter: sync now"
        if (cur.kind === "stat" && cur.copy !== undefined) return "Enter: copy"
        if (cur.kind === "hubterm" || cur.kind === "syncterm") return "Enter: open in a terminal"
        if (cur.kind === "setsync") return sync.syncing ? "" : "Enter: sync the settings now"
        return ""
    }
    function opened() { hub.read() }
    function entered(level) { if (level === "hub") { hub.message = ""; hub.read(); sync.message = ""; sync.read() } }
    function shiftActivate(item) {}

    function items(level, q) {
        if (level === "hub") return { all: rows().map(row) }
        return []
    }

    function activate(it) {
        if (it.kind === "hubterm") {
            launcher.open = false
            Quickshell.execDetached(launcher.term('"$1" hub ' + it.sub_cmd, s.bin))
            return true
        }
        if (it.kind === "syncterm") {
            launcher.open = false
            Quickshell.execDetached(launcher.term('"$1" sync ' + it.sub_cmd, s.bin))
            return true
        }
        if (it.kind === "setsync") { sel(); sync.sync(); return true }
        if (it.kind === "hubsync") { sel(); hub.sync(); return true }
        return false
    }

    function rows() {
        if (!hub.joined) return [
            { kind: "note", name: "Not joined to a Hub. Tasks stays on this computer only." },
            // setup asks where the Hub goes (here, another machine over ssh, one running already); join finds it in
            // the tailnet. Each ends joined, and the page's status timer then shows the joined rows.
            { kind: "hubterm", name: "Set up a Hub…", glyph: "server-cog", sub_cmd: "setup", summary: "nightdrive hub setup" },
            { kind: "hubterm", name: "Join a Hub…", glyph: "log-in", sub_cmd: "join", summary: "nightdrive hub join" },
            { kind: "note", name: hub.onceSaid + " (docs: Hub)" }
        ]
        const url = hub.st.url
        // What the last try met, and what each app's sync did, go in a row's second line (`sub`), which wraps on a
        // narrow card where a name or a hint would be cut
        const r = [
            // The address on its own line, which wraps: a tailnet name with its port is cut beside the name on a
            // small screen. Enter copies it.
            { kind: "stat", name: "Hub", glyph: "server", copy: url, sub: url, summary: copied === url ? "copied" : "" },
            Object.assign({ kind: "stat", name: "Last sync", summary: hub.lastSync, glyph: hub.glyph }, hub.trouble !== "" ? { sub: hub.trouble } : {}),
            Object.assign({ kind: "hubsync", name: "Sync now", glyph: "refresh-cw", summary: hub.syncing ? "syncing…" : "" },
                          hub.message !== "" ? { sub: hub.message } : {})
        ]
        const off = hub.offsite
        if (off)
            r.splice(2, 0, Object.assign({ kind: "stat", name: "The Hub's backup", summary: off.text, glyph: off.wrong ? "circle-alert" : "archive" },
                                         off.said !== "" ? { sub: off.said } : {}))
        // join asks in a terminal, after saying whose machine it is: the person decides there, not by one Enter here
        if (hub.changed)
            r.splice(2, 0, { kind: "hubterm", name: "Use the new Hub…", glyph: "log-in", sub_cmd: "join " + quote(url || ""),
                             summary: "nightdrive hub join" })
        if (hub.apps.length) {
            r.push({ kind: "header", name: "Apps" })
            hub.apps.forEach(a => r.push({ kind: "stat", name: a.name, glyph: a.glyph, sub: a.said }))
        }
        r.push.apply(r, settingsRows())
        r.push({ kind: "note", name: (hub.live ? "Syncs on every change, here or on the Hub"
                                               : "Syncs every few minutes (on every change: nightdrive hub timer on)") + ". Leave: nightdrive hub leave" })
        return r
    }

    // Settings: the theme and the top bar through `nightdrive sync` (#3359)
    function settingsRows() {
        const r = [{ kind: "header", name: "Settings" }]
        if (!sync.joined) return r.concat([
            { kind: "syncterm", name: "Sync settings…", glyph: "folder-sync", sub_cmd: "join", summary: "nightdrive sync join" },
            { kind: "note", name: sync.joinSaid + " (docs: Settings on several machines)" }
        ])
        if (sync.conflict)
            return r.concat([{ kind: "syncterm", name: "Choose between two values…", glyph: "git-merge", sub_cmd: "",
                               summary: "nightdrive sync", sub: sync.conflictSaid }])
        r.push(Object.assign({ kind: "setsync", name: "Sync settings", glyph: "refresh-cw",
                               summary: sync.syncing ? "syncing…" : sync.lastSync },
                             sync.said !== "" ? { sub: sync.said } : {}))
        if (sync.missing.length)
            r.push({ kind: "syncterm", name: "Install programs from your other computers…", glyph: "package-plus",
                     sub_cmd: "programs install", summary: sync.missing.length + "", sub: sync.missing.join(", ") })
        if (sync.gone.length)
            r.push({ kind: "note", name: "Removed on another computer, still here: " + sync.gone.join(", ")
                                         + " (Launcher › System › Remove)" })
        return r
    }
}
