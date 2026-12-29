import Quickshell
import qs
import qs.prefs

// Apps: which app opens what, the Hyper keys, what starts at login or stays in the background, Nightdrive's own on and
// off, and Firefox's and Home Assistant's settings (the launcher's DefaultAppsLevels, AppKeyLevels, BackgroundAppsLevels,
// InstallLevels, BehaviourLevels and HomeLevels). Each is a page of its own. Installing stays in the launcher
SettingsPage {
    id: page
    function read() {
        installed.read(); login.read(); background.read()
        defaults.read(); picker.read(); keys.read(); plugins.read(); firefox.read()
        Home.prefs.read()
        if (inside === "home-assistant") Home.refresh()
    }
    onInsideChanged: {
        settle()
        if (inside === "home-assistant") Home.refresh()     // asks Home Assistant itself, so only there
    }
    InstalledApps { id: installed }
    LoginApps { id: login; onFailed: why => page.said(why, true); onLoadedChanged: page.settle() }
    BackgroundApps { id: background; onFailed: why => page.said(why, true); onListedChanged: if (!page.settled) page.settle() }
    DefaultApps { id: defaults; onFailed: why => page.said(why, true) }
    PickerPrefs { id: picker; onFailed: why => page.said(why, true) }
    AppKeyPrefs { id: keys; onWritten: (job, error) => { if (error || job) page.said(error || job, error !== "") } }
    PluginList { id: plugins; onFailed: why => page.said(why, true) }
    FirefoxPrefs { id: firefox; onFailed: why => page.said(why, true) }

    // The pages of every app: those on come first, as they were when the page opened, so turning one doesn't move the rows
    property var first: []
    property bool settled: false
    function settle() {
        settled = inside === "startup" ? login.loaded : inside === "background-apps" ? background.listed !== null : false
        first = !settled ? [] : inside === "startup" ? login.ids.slice() : background.rows(installed.list).filter(r => r.on).map(r => r.name)
    }
    function onFirst(rows, isFirst) {
        const top = rows.filter(isFirst)
        return top.concat(rows.filter(r => !isFirst(r)).map(r => top.some(t => !t.deep) ? Object.assign(r, { section: "Other apps" }) : r))
    }
    function count(n) { return n ? n + (n === 1 ? " app" : " apps") : "None" }

    readonly property var startupRows: onFirst(installed.list.map(a => ({ id: a.id, name: a.name, icon: a.icon, glyph: "app-window", words: a.words,
        deep: a.hidden && !login.has(a.id) && first.indexOf(a.id) < 0, on: login.has(a.id), set: on => login.set(a.id, on),
        note: login.has(a.id) && background.isOn(a.name) ? "Starts in the background" : undefined })), r => first.indexOf(r.id) >= 0)

    readonly property var backgroundRows: background.listed === null ? [] : onFirst(background.rows(installed.list).map(r => ({
        id: r.app ? r.app.id : "gone:" + r.name, name: r.name, icon: r.app ? r.app.icon : "", glyph: "app-window", words: r.app ? r.app.words : r.cls,
        deep: r.app !== null && r.app.hidden && !r.on && first.indexOf(r.name) < 0, on: r.on, set: on => background.set(r, on),
        note: !r.app ? "Not installed" : r.local ? "In background-apps.local" : undefined })), r => first.indexOf(r.name) >= 0)

    // The kinds of file, each a choice of its apps. More of them are in the launcher's Install › Software: a search, or its categories
    function findMore(kind) {
        Quickshell.execDetached(kind.more.startsWith("cat:") ? ["qs", "ipc", "call", "launcher", "openLevel", "software"]
            : ["sh", "-c", 'qs ipc call launcher openLevel swsearch && qs ipc call launcher setQuery "$1"', "_", kind.more])
    }
    readonly property var kindRows: (defaults.kinds || []).map(k => ({ id: k.key, kind: "choice", name: k.name, glyph: k.glyph,
        value: k.current ? k.current.id : undefined, text: k.current ? k.current.name : "None",
        options: k.apps.map(a => ({ id: a.id, name: a.name, icon: a.icon })).concat([{ id: "more", name: "Find more to install…", glyph: "arrow-up-right", line: k.apps.length > 0 }]),
        pick: id => { if (id === "more") findMore(k); else if (!k.current || id !== k.current.id) defaults.set(k.key, id) } }))
        // Not a kind of file, but the same question: whose window the apps open to pick one
        .concat(picker.there ? [{ id: "open-save", name: "Files as the Open and Save window", glyph: "folder-open",
            note: picker.note || undefined, wraps: true, on: picker.on, set: on => picker.set(on) }] : [])

    // A key in use, by its app; its page changes either. The row is the key's: moved, it goes, or has its default again
    function shortcut(k) {
        const app = keys.opens(k), name = keys.appName(k), hyper = "Hyper " + k.key
        return { id: k.key, kind: "page", name: name, title: hyper, icon: keys.appIcon(k), glyph: k.set && !k.app ? "circle-slash" : "app-window", text: hyper,
            words: hyper + " " + (k.default ? k.default.name : ""), note: k.set && k.default && k.default.app !== app ? "Default: " + k.default.name : undefined, rows: [
            { id: "app", kind: "choice", name: "App", glyph: "app-window", value: app, text: name, search: true, off: keys.busy,
              options: keys.appsFor(app).map(a => ({ id: a.id, name: a.name, icon: a.icon })), pick: id => { if (id !== app) keys.use(k.key, id) } },
            { id: "key", kind: "choice", name: "Key", glyph: "keyboard", value: k.key, text: hyper, off: keys.busy || !keys.movable(k),
              options: [{ id: k.key, name: hyper }].concat(freeKeys), pick: to => { if (to !== k.key) keys.move(k.key, to, "Hyper " + to + " opens " + name) } }]
            .concat(k.set && k.default ? [{ id: "default", kind: "action", name: "Back to the default", glyph: "rotate-ccw", text: k.default.name, off: keys.busy, run: () => keys.reset(k.key) }] : [],
                    k.app || !k.set ? [{ id: "none", kind: "action", name: "No app", glyph: "circle-slash", note: "Hyper " + k.key + " does nothing", off: keys.busy, run: () => keys.clear(k.key) }] : []) }
    }
    readonly property var freeKeys: keys.free.map(f => ({ id: f.key, name: "Hyper " + f.key, detail: f.was ? "Default: " + f.was : "" }))
    readonly property var shortcutRows: !keys.info ? [] : [{ id: "add", kind: "page", name: "Add a shortcut…", title: "New shortcut", glyph: "plus", filter: "Search apps",
            rows: keys.appsFor("").map(a => ({ id: a.id, kind: "choice", name: a.name, icon: a.icon, glyph: "app-window", text: "", options: freeKeys, off: keys.busy,
                pick: key => keys.use(key, a.id, "Hyper " + key + " opens " + a.name) })) }]
        .concat(keys.info.keys.map(shortcut))

    readonly property var homeRows: Home.prefs.kinds.map(k => ({ id: k[1][0], name: k[0], glyph: Home.kindIcon(k[1][0]),
        on: k[1].some(d => Home.hidden.indexOf(d) < 0), set: on => Home.prefs.set(k[1], !on),
        text: Home.loaded && Home.error === "" ? String(Home.states.filter(e => k[1].indexOf(e.domain) >= 0).length) : "" }))

    controls: ({
        "default-apps": { kind: "page", rows: kindRows },
        "app-shortcuts": { kind: "page", filter: "Search shortcuts", rows: shortcutRows },
        "startup": { kind: "page", filter: "Search apps", text: login.loaded ? count(installed.list.filter(a => login.has(a.id)).length) : "", rows: startupRows },
        "background-apps": { kind: "page", filter: "Search apps", text: background.listed ? count(backgroundRows.filter(r => r.on).length) : "", rows: backgroundRows },
        "nightdrive-apps": { kind: "page", text: plugins.apps.some(a => a.off) ? plugins.apps.filter(a => a.off).length + " off" : "",
            rows: plugins.apps.map(a => ({ id: a.id, name: a.name, glyph: a.icon, on: !a.off, set: on => plugins.set(a.id, on) }))
                .concat(plugins.list && !plugins.apps.length ? [{ id: "none", kind: "info", name: "None installed", glyph: "app-window" }] : []) },
        "firefox": { kind: "page", rows: firefox.switches.map(s => ({ id: s.key, name: s.name, glyph: s.glyph, note: s.sub, on: firefox.isOn(s), off: !firefox.values, set: on => firefox.set(s, on) }))
                .concat([{ id: "restart", kind: "info", name: "Changes apply when Firefox restarts", glyph: "info" }]) },
        "home-assistant": { kind: "page", rows: homeRows }
    })
}
