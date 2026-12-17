import QtQuick
import Quickshell

// The launcher's Settings › Game Mode (#4589): Off, While playing (on as a game starts, off as it ends) or Always. The
// choice and the state are hypr/scripts/game-mode's, as for the switch in the Games window; the Settings row shows
// both ("While playing", "While playing · on now"). On a machine without power-profiles-daemon's performance profile
// there is no row. Launcher.qml asks it like its other Levels files (levels, titles, parents, items, activate, footer,
// entered).
Item {
    id: g
    property var launcher: null

    readonly property var levels: ["gamemode"]
    readonly property var titles: ({ gamemode: "Settings › Game Mode" })
    readonly property var parents: ({ gamemode: "settings" })
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/game-mode"
    // The script's words (status --json's mode), the rows' and what each does
    readonly property var modes: [["off", "Off", "The CPU saves power as usual"],
                                  ["playing", "While playing", "On only while a game runs"],
                                  ["always", "Always", "On until you turn it off"]]

    property var status: null        // { state: on|off, mode, available, games }, null until read
    readonly property string mode: status ? status.mode : ""
    readonly property string summary: {
        const m = modes.find(x => x[0] === mode)
        return !m ? "" : m[1] + (mode === "playing" && status.state === "on" ? "  ·  on now" : "")
    }
    readonly property var rows: status && status.available
        ? [{ kind: "nav", name: "Game Mode", glyph: "gamepad-2", target: "gamemode", summary: summary || undefined }] : []

    Sh {
        id: proc
        script: '"' + g.script + '" status --json'
        onResult: text => {
            try { g.status = JSON.parse(text) } catch (e) { g.status = null }
            const l = g.launcher
            if (l && l.level === "gamemode" && l.query === "") l.selectWhere(r => r.value === g.mode)
        }
    }
    // A rule may hold or cancel the change, so what came of it is read again
    Sh { id: setProc; onResult: proc.reread() }

    function footer(level, query) { return level === "gamemode" ? "Enter: use it" : "" }
    function opened() { proc.reread() }        // its row is in Settings and in the root search
    function entered(level) { if (level === "gamemode") proc.reread() }
    function shiftActivate(it) {}

    function items(level, q) {
        if (level !== "gamemode") return []
        const rows = modes.map(m => ({ kind: "gamemode", value: m[0], name: m[1],
                                       summary: m[0] === "playing" && status && !status.games ? "Needs the Games app" : m[2],
                                       glyph: m[0] === mode ? "check" : "gamepad-2" }))
        return { all: rows.concat([{ kind: "note", name: "Disables CPU power saving, so games stutter less. Consumes more power and battery" }])
                         .map(it => ({ item: it, text: it.kind === "note" ? "" : it.name, extra: "" })) }
    }

    function activate(it) {
        if (it.kind !== "gamemode") return false
        if (it.value === mode || setProc.running) { launcher.shakeNow(); return true }
        launcher.keepSelection()
        setProc.command = [script, it.value, "--by", "launcher"]
        setProc.running = true
        return true
    }
}
