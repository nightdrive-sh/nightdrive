import QtQuick
import Quickshell
import qs.prefs

// The launcher's Settings › Apps › In the background (#5270): which apps ⌘W only hides (to special:bg, still running) and
// which never raise themselves. A switch on every installed app, in a fixed order (a toggle doesn't move rows); first
// the apps listed by name that aren't among them (a choice whose app was removed), so they can still be turned off.
// Data and changes: prefs/BackgroundApps.qml (Nightdrive's list, background-apps.local and the choices made here).
// Launcher.qml asks it like its other Levels files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: d
    property var launcher: null
    readonly property var listed: bg.listed

    readonly property var levels: ["bgapps"]
    readonly property var titles: ({ bgapps: "Apps › In the background" })
    readonly property var parents: ({ bgapps: "appsettings" })
    readonly property var settingsItems: [{ kind: "nav", name: "In the background", glyph: "square-stack", target: "bgapps",
                                            sub: "⌘W hides them, they keep running" }]

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        return cur.kind === "bgapp" ? "Enter: in the background on/off" : ""
    }
    function opened() {}
    function entered(level) { bg.read() }
    function shiftActivate(item) {}

    function items(level, q) {
        if (listed === null) return [{ kind: "hint", name: "Loading…" }]
        const apps = launcher.appState.appEntries("").filter(a => a.item.entry !== undefined).sort((a, b) => a.text.localeCompare(b.text))
        const as = apps.map(a => ({ id: launcher.appState.appId(a.item), name: a.item.name, startupClass: a.item.entry.startupClass, from: a }))
        return { all: bg.rows(as).map(r => r.app === null
            ? { item: { kind: "bgapp", name: r.name, glyph: "app-window", sub: "Not installed · " + r.cls, switchOn: r.on, row: r }, text: r.name, extra: r.cls }
            : { item: { kind: "bgapp", name: r.name, iconFile: r.app.from.item.icon || "", switchOn: r.on, row: r,
                        sub: r.local ? "In background-apps.local" : undefined }, text: r.app.from.text, extra: r.app.from.extra }) }
    }

    function activate(it) {
        if (it.kind !== "bgapp") return false
        bg.set(it.row, !it.switchOn)
        return true
    }

    BackgroundApps {
        id: bg
        onChanging: d.launcher.keepSelection()
        onWritten: d.launcher.appState.rereadBackground()
        onFailed: why => Quickshell.execDetached(["notify-send", "-u", "critical", "-a", "Background apps", "Couldn't change it", why])
    }
}
