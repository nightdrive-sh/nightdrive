import QtQuick
import Quickshell

// The launcher's Settings › Apps › In the background (#5270): which apps ⌘W only hides (to special:bg, still running) and
// which never raise themselves. A switch on every installed app, in a fixed order (a toggle doesn't move rows); first
// the apps listed by name that aren't among them (a choice whose app was removed), so they can still be turned off.
// Data and changes: hypr/scripts/background-apps (Nightdrive's list, background-apps.local and the choices made here).
// Launcher.qml asks it like its other Levels files (levels, titles, parents, items, activate, footer, entered).
Item {
    id: d
    property var launcher: null
    property var listed: null                // background-apps --json: [{ name, class, from, on }]
    property var pending: ({})               // name -> on, a toggle not yet read back: the switch flips at once

    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/background-apps"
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
    function entered(level) { listProc.reread() }
    function shiftActivate(item) {}

    function byName() {
        const m = {}
        for (const e of listed || []) m[e.name] = e
        return m
    }
    // A class regex for an app not listed yet: its .desktop's StartupWMClass (web apps: chrome-<site>-Default), its id
    // (a Wayland app's app_id) and the id's last part (org.mozilla.firefox's window is "firefox"). Whole and escaped: the
    // readers take it as a search (bash =~, jq, RE2, JS).
    function classNames(item) {
        const id = launcher.appState.appId(item).replace(/\.desktop$/, "")
        return [(item.entry && item.entry.startupClass) || "", id, id.indexOf(".") > 0 ? id.split(".").pop() : ""]
            .filter((c, i, a) => c !== "" && a.indexOf(c) === i)
    }
    function classOf(item) {
        const esc = classNames(item).map(c => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
        return esc.length === 1 ? "^" + esc[0] + "$" : "^(" + esc.join("|") + ")$"
    }
    function isOn(name) {
        if (pending[name] !== undefined) return pending[name]
        const e = byName()[name]
        return e !== undefined && e.on
    }
    // Whether the line listed under an installed app's name is this app's: the list goes by name, and a native app may
    // share its name with a listed web app (Slack). Not its: shown off, and turning it on gives it a class of its own.
    function ownLine(item, e) {
        if (e === undefined) return false
        try { const re = new RegExp(e["class"]); return classNames(item).some(c => re.test(c)) } catch (err) { return true }
    }

    function items(level, q) {
        if (listed === null) return [{ kind: "hint", name: "Loading…" }]
        const apps = launcher.appState.appEntries("").filter(a => a.item.entry !== undefined)
        const names = {}
        for (const a of apps) names[a.item.name] = true
        // A name listed (yours, not Nightdrive's: its list names apps you may not have) that no installed app has
        const orphans = listed.filter(e => e.from !== "nightdrive" && !names[e.name]).map(e => ({
            item: { kind: "bgapp", name: e.name, glyph: "app-window", sub: "Not installed · " + e["class"], switchOn: isOn(e.name),
                    cls: e["class"] }, text: e.name, extra: e["class"] }))
        const by = byName()
        const rows = apps.map(a => {
            const e = by[a.item.name], own = ownLine(a.item, e)
            return { item: { kind: "bgapp", name: a.item.name, iconFile: a.item.icon || "", own: own,
                             switchOn: own || pending[a.item.name] !== undefined ? isOn(a.item.name) : false,
                             cls: own ? e["class"] : classOf(a.item),
                             sub: own && e.from === "local" ? "In background-apps.local" : undefined },
                     text: a.text, extra: a.extra }
        })
        rows.sort((a, b) => a.text.localeCompare(b.text))
        return { all: orphans.concat(rows) }
    }

    function activate(it) {
        if (it.kind !== "bgapp") return false
        launcher.keepSelection()
        const on = !it.switchOn
        const p = Object.assign({}, pending); p[it.name] = on; pending = p
        // A listed app's own line stays; an app not listed, or whose name's line is another app's, takes the class
        // worked out here (its own row is then off, so a change of it is always on)
        const listedLine = byName()[it.name] !== undefined && it.own !== false
        setProc.run([script, "set", it.name, on ? "on" : "off"].concat(on && !listedLine ? [it.cls] : []))
        return true
    }

    Sh {
        id: listProc
        command: [d.script, "--json"]
        onResult: text => {
            let v
            try { v = JSON.parse(text) } catch (e) { return }
            if (setProc.busy) return            // a later toggle is still on its way: its read comes after it
            d.launcher.keepSelection()
            d.listed = v
            d.pending = ({})
        }
    }
    // One at a time, in order (#4755); background-apps says why it failed on stderr, which ShQueue merges into the text
    ShQueue {
        id: setProc
        onDone: (job, text, code) => {
            if (code !== 0)
                Quickshell.execDetached(["notify-send", "-u", "critical", "-a", "Background apps", "Couldn't change it", text.trim() || "background-apps failed"])
            if (!busy) { listProc.reread(); d.launcher.appState.rereadBackground() }
        }
    }
}
