import QtQuick
import Quickshell
import qs.prefs

// The launcher's Settings › Apps › App shortcuts: which app Hyper (Caps Lock) + a letter or digit opens. One row per key
// in use, yours and the defaults (Nightdrive's, the plugins', your config's). "Add a shortcut" asks for the app, then a
// free key. Enter on a key in use asks for its new key (the free ones), and below them offers to change its app, put its
// default back or leave it free. Only these keys: the other shortcuts stay in the config files (hypr/bindings.lua, local.lua).
// Data and changes: prefs/AppKeyPrefs.qml (hypr/scripts/app-keys). Launcher.qml asks it like DefaultAppsLevels (levels, titles, parents, items,
// activate, footer, entered).
Item {
    id: d
    property var launcher: null
    readonly property var info: keys.info
    property bool adding: false              // Add a shortcut (app, then key) rather than changing a key in use
    property string key: ""                  // the key being changed (App shortcuts › Hyper B)
    property var app: ({ id: "", name: "" }) // Add a shortcut: the app chosen
    property string done: ""                 // the key just set: the cursor goes to it back in the list

    readonly property var levels: ["appkeys", "appkeyapp", "appkeykey"]
    readonly property var titles: ({ appkeys: "Apps › App shortcuts",
                                     appkeyapp: adding ? "App shortcuts › New" : "Hyper " + key + " › App",
                                     appkeykey: adding ? "App shortcuts › " + app.name : "App shortcuts › Hyper " + key })
    readonly property var parents: ({ appkeys: "appsettings", appkeyapp: adding ? "appkeys" : "appkeykey", appkeykey: adding ? "appkeyapp" : "appkeys" })
    readonly property var settingsItems: [{ kind: "nav", name: "App shortcuts", glyph: "keyboard", target: "appkeys" }]

    function footer(level, query) {
        const cur = launcher.results[launcher.selIndex] || {}
        if (cur.kind === "appkey") return "Enter: change"
        if (cur.kind === "appkeyadd") return "Enter: choose the app"
        if (cur.kind === "appkeyapp") return cur.current ? "" : adding ? "Enter: choose the key" : "Enter: use this"
        if (cur.kind === "appkeyto") return adding ? "Enter: use this key" : "Enter: move here"
        if (cur.kind === "appkeyval") return "Enter: use this"
        if (cur.kind === "appkeychange") return "Enter: choose"
        return ""
    }
    function opened() {}
    property bool fresh: false               // just entered: the cursor goes to the current one once the list is read
    function entered(level) { fresh = true; keys.read() }
    function shiftActivate(item) {}

    function open() { return keys.find(key) }
    function note(text) { return { item: { kind: "note", name: text }, text: "" } }
    function row(item, text, extra) { return { item: item, text: text, extra: extra || "" } }

    function items(level, q) {
        if (info === null) return [{ kind: "hint", name: "Loading…" }]
        if (level === "appkeys") {
            const rows = info.keys.map(k => row({
                kind: "appkey", key: k.key, capKeys: "Hyper " + k.key,
                name: keys.appName(k),
                sub: !k.set ? "Default · " + k.default.from : k.default ? "Default: " + k.default.name : undefined,
                dimmed: k.set && !k.app,
                iconFile: keys.appIcon(k) || undefined,
                glyph: k.app || (!k.set && k.default.icon) ? undefined : k.set ? "circle-slash" : "app-window"
            }, k.app ? k.app.name : k.default ? k.default.name : "", "hyper " + k.key))
            return { all: [row({ kind: "appkeyadd", name: "Add a shortcut", glyph: "plus", chevron: true }, "Add a shortcut", "new")]
                              .concat(rows, [note("The other shortcuts are in ~/.config/hypr/bindings.lua")]) }
        }
        const k = open()
        if (level === "appkeyapp") {
            const cur = !adding && k && k.app ? k.app.id : ""
            return { all: keys.appsFor(cur).map(a => row({ kind: "appkeyapp", id: a.id, name: a.name, current: a.id === cur,
                                                   iconFile: a.icon, trailGlyph: a.id === cur ? "check" : undefined }, a.name, a.id)) }
        }
        // appkeykey: the free keys, and for a key in use first what else can be done with it. A default whose app isn't
        // known (app-keys finds it by name) can't move.
        // a free key can be one whose default you left without an app: that default shows on its row
        const free = keys.free.map(f => row({ kind: "appkeyto", key: f.key, name: "Hyper " + f.key, glyph: "keyboard",
                                              sub: f.was ? "Default: " + f.was : undefined }, "Hyper " + f.key, f.key))
        if (adding) return { all: free }
        const other = [row({ kind: "header", name: "Other" }, ""),
                       row({ kind: "appkeychange", name: "Change the app", glyph: "app-window", chevron: true }, "Change the app", "app")]
        if (k && k.set && k.default)
            other.push(row({ kind: "appkeyval", act: "reset", name: "Default: " + k.default.name, sub: k.default.from, glyph: "rotate-ccw" }, "Default", "default"))
        if (k && (k.app || !k.set))   // in use: leave it free (a key with no default just goes)
            other.push(row({ kind: "appkeyval", act: "clear", name: "No app", glyph: "circle-slash" }, "No app", "none remove"))
        return { all: (k && keys.movable(k) ? [row({ kind: "header", name: "New key" }, "")].concat(free) : []).concat(other) }
    }

    function activate(it) {
        if (it.kind === "appkey") { adding = false; key = it.key; launcher.go("appkeykey"); return true }
        if (it.kind === "appkeyadd") { adding = true; launcher.go("appkeyapp"); return true }
        if (it.kind === "appkeychange") { launcher.go("appkeyapp"); return true }
        if (it.kind === "appkeyapp") {
            if (it.current) { launcher.shakeNow(); return true }
            if (adding) { app = { id: it.id, name: it.name }; launcher.go("appkeykey"); return true }
            changed(key, keys.use(key, it.id))
            return true
        }
        if (it.kind === "appkeyto") {
            changed(it.key, adding ? keys.use(it.key, app.id) : keys.move(key, it.key))
            return true
        }
        if (it.kind === "appkeyval") { changed(key, it.act === "reset" ? keys.reset(key) : keys.clear(key)); return true }
        return false
    }
    // selectKey: the key the cursor goes to, back in the list
    function changed(selectKey, going) { if (going) done = selectKey; else launcher.shakeNow() }

    AppKeyPrefs {
        id: keys
        onChanging: if (!d.fresh) d.launcher.keepSelection()
        onLoaded: {
            const l = d.launcher
            if (d.fresh && l.level === "appkeyapp" && l.query === "") l.selectCurrent(r => r.current === true)
            if (d.fresh && l.level === "appkeys" && l.query === "" && d.done !== "") { l.selectWhere(r => r.key === d.done); d.done = "" }
            d.fresh = false
        }
        // then back to the list, which is read again (entered)
        onWritten: (job, error) => {
            if (error !== "") Quickshell.execDetached(["notify-send", "-u", "critical", "-a", "App shortcuts", "Couldn't change it", error])
            d.launcher.go("appkeys")
        }
    }
}
