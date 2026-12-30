import QtQuick
import qs.prefs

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
    // What it is and how it is set: prefs/, which Settings' System page uses too
    GameModePrefs {
        id: game
        onDone: { const l = g.launcher; if (l && l.level === "gamemode" && l.query === "") l.selectCurrent(r => r.value === game.mode) }
    }
    readonly property string summary: game.name + (game.onNow ? "  ·  on now" : "")
    readonly property var rows: game.available
        ? [{ kind: "nav", name: "Game Mode", glyph: "gamepad-2", target: "gamemode", summary: summary || undefined }] : []

    function footer(level, query) { return level === "gamemode" ? "Enter: use it" : "" }
    function opened() { game.read() }        // its row is in Settings and in the root search
    function entered(level) { if (level === "gamemode") game.read() }
    function shiftActivate(it) {}

    function items(level, q) {
        if (level !== "gamemode") return []
        const rows = game.modes.map(m => ({ kind: "gamemode", value: m[0], name: m[1],
                                       summary: m[0] === "playing" && game.status && !game.games ? "Needs the Games app" : m[2],
                                       glyph: m[0] === game.mode ? "check" : "gamepad-2" }))
        return { all: rows.concat([{ kind: "note", name: game.about }])
                         .map(it => ({ item: it, text: it.kind === "note" ? "" : it.name, extra: "" })) }
    }

    function activate(it) {
        if (it.kind !== "gamemode") return false
        if (it.value === game.mode || game.busy) { launcher.shakeNow(); return true }
        launcher.keepSelection()
        game.set(it.value)
        return true
    }
}
