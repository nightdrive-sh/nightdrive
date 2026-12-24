import Quickshell
import qs

// Which apps ⌘W only hides (to special:bg, still running) and which never raise themselves (#5270). hypr/scripts/background-apps
// has the list: Nightdrive's, background-apps.local and the choices made here.
Scope {
    id: p
    property var listed: null               // background-apps --json: [{ name, class, from, on }], null until read
    property var pending: ({})              // name -> on, a change not yet read back: the switch flips at once
    signal changing()                       // the rows are about to change
    signal written()                        // … and the list that is in use has
    signal failed(string why)
    readonly property string script: Quickshell.env("HOME") + "/.config/hypr/scripts/background-apps"

    readonly property var byName: {
        const m = {}
        for (const e of listed || []) m[e.name] = e
        return m
    }
    // A class regex for an app not listed yet: its .desktop's StartupWMClass (web apps: chrome-<site>-Default), its id
    // (a Wayland app's app_id) and the id's last part (org.mozilla.firefox's window is "firefox"). Whole and escaped: the
    // readers take it as a search (bash =~, jq, RE2, JS).
    function classNames(app) {
        const id = app.id.replace(/\.desktop$/, "")
        return [app.startupClass || "", id, id.indexOf(".") > 0 ? id.split(".").pop() : ""].filter((c, i, a) => c !== "" && a.indexOf(c) === i)
    }
    function classOf(app) {
        const esc = classNames(app).map(c => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))
        return esc.length === 1 ? "^" + esc[0] + "$" : "^(" + esc.join("|") + ")$"
    }
    function isOn(name) { return pending[name] !== undefined ? pending[name] : byName[name] !== undefined && byName[name].on }
    // Whether the line listed under an installed app's name is this app's: the list goes by name, and a native app may
    // share its name with a listed web app (Slack). Not its: shown off, and turning it on gives it a class of its own.
    function ownLine(app, e) {
        if (e === undefined) return false
        try { const re = new RegExp(e["class"]); return classNames(app).some(c => re.test(c)) } catch (err) { return true }
    }

    // apps: InstalledApps' list, or as much of it. → [{ app, name, cls, own, on, local }], in its order; first the apps
    // listed by name that aren't among them (a choice whose app was removed; not Nightdrive's: its list names apps you may
    // not have), so they can still be turned off: app null
    function rows(apps) {
        const names = {}
        for (const a of apps) names[a.name] = true
        const orphans = (listed || []).filter(e => e.from !== "nightdrive" && !names[e.name])
            .map(e => ({ app: null, name: e.name, cls: e["class"], own: true, on: isOn(e.name), local: false }))
        return orphans.concat(apps.map(a => {
            const e = byName[a.name], own = ownLine(a, e)
            return { app: a, name: a.name, own: own, cls: own ? e["class"] : classOf(a), on: own || pending[a.name] !== undefined ? isOn(a.name) : false,
                     local: own && e.from === "local" }
        }))
    }
    function set(row, on) {
        changing()
        const n = Object.assign({}, pending); n[row.name] = on; pending = n
        // A listed app's own line stays; an app not listed, or whose name's line is another app's, takes the class
        // worked out here (its own row is then off, so a change of it is always on)
        const listedLine = byName[row.name] !== undefined && row.own
        writer.write([script, "set", row.name, on ? "on" : "off"].concat(on && !listedLine ? [row.cls] : []))
    }

    function read() { reader.reread() }
    Sh {
        id: reader
        command: [p.script, "--json"]
        onResult: text => {
            let v
            try { v = JSON.parse(text) } catch (e) { return }
            if (writer.busy) return         // a later change is still on its way: its read comes after it
            p.changing()
            p.listed = v
            p.pending = ({})
        }
    }
    Writes {
        id: writer
        name: "background-apps"
        onWritten: (job, text, code) => {
            if (code !== 0) p.failed(text.trim() || "background-apps failed")
            if (!busy) { p.read(); p.written() }
        }
    }
}
