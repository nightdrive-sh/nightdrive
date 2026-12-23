import QtQuick
import Quickshell
import qs

// Keep Awake's part of the launcher (plugin-parts lists it while the plugin is on): Tools › Keep Awake, the same as its
// top bar menu (KeepAwakeMenu.qml): the switch, and how long. KeepAwakeState.qml reads and sets it (bin/keep-awake).
// Launcher.qml asks it like its own level files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: k
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    KeepAwakeState { id: awake }
    readonly property string state: !awake.on ? (awake.held ? "while " + awake.held : "off") : awake.until ? "until " + awake.clock(awake.until * 1000) : "on"

    // A row in Tools (Launcher.qml's statics.tools), found by the root search too
    readonly property var toolItems: [{ kind: "nav", name: "Keep Awake", glyph: "coffee", target: "keepawake", summary: state,
                                        extra: "caffeine amphetamine prevent sleep screensaver lock idle awake" }]
    readonly property var levels: ["keepawake"]
    readonly property var titles: ({ keepawake: "Tools › Keep Awake" })
    readonly property var parents: ({ keepawake: "tools" })

    function footer(level, query) { return "Enter: keep awake for that long" }
    function opened() { awake.read() }
    function entered(level) { awake.read() }
    function shiftActivate(it) {}

    function items(level, q) {
        if (level !== "keepawake") return []
        const now = Date.now()
        return [{ kind: "awakeswitch", name: "Keep Awake", glyph: "coffee", switchOn: awake.on,
                  summary: awake.on && awake.until ? "until " + awake.clock(awake.until * 1000) : undefined }]
            .concat(awake.held ? [{ kind: "note", name: awake.heldText }] : [])
            .concat([{ kind: "header", name: "How long" }])
            .concat(awake.choices.map(c => ({ kind: "awake", min: c.min, name: c.label, glyph: c.min ? "timer" : "infinity",
                                              summary: awake.ends(c, now) || undefined, trailGlyph: awake.current(c) ? "check" : undefined })))
            .concat([{ kind: "note", name: "While on: no screensaver or lock, and the lid doesn't put it to sleep." }])
    }

    function activate(it) {
        if (it.kind === "awakeswitch") { launcher.keepSelection(); awake.toggle(); return true }
        if (it.kind === "awake") { launcher.keepSelection(); awake.pick(it.min); return true }
        return false
    }
}
