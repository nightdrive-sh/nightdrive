import QtQuick
import Quickshell
import Quickshell.Io
import qs

// What the top bar can show and in what order (split from TopBar.qml, which runs and draws the ones shown): the modules of
//   ~/.config/topbar/modules.jsonc (+ local.modules.jsonc)   in their order
//   ~/.local/state/nightdrive/plugins.d/bar.json             the installed plugin folders' modules, menus, icon sizes
//                                                             (hypr/scripts/plugin-parts)
//   ~/.config/nightdrive/settings/bar.json                    hidden, order: the user's (the shared settings, NdSettings)
// Changed in the launcher's and Settings' Top bar › Items, and by ⌘+drag in the bar.
Scope {
    id: tb
    readonly property string dir: Quickshell.env("HOME") + "/.config/topbar"
    property var publicModules: []
    property var localModules: []
    // The plugin folders' parts: { modules, menus: { name: path of its <Name>Menu.qml }, sizes: { name: px },
    // levels: [paths of its <Name>Levels.qml, the launcher's], today: [paths of its <Name>Today.qml, CalendarMenu's],
    // dialogs: [paths of its <Name>Dialog.qml, windows of their own that shell.qml makes] }
    property var plugin: ({ modules: [], menus: ({}), sizes: ({}), levels: [], today: [], dialogs: [] })
    FileView {
        path: Quickshell.env("HOME") + "/.local/state/nightdrive/plugins.d/bar.json"; watchChanges: true; onFileChanged: reload(); printErrors: false
        onLoaded: {
            let v = null
            try { v = JSON.parse(text()) } catch (e) {}
            if (v) tb.plugin = { modules: v.modules || [], menus: v.menus || {}, sizes: v.sizes || {}, levels: v.levels || [], today: v.today || [],
                                 dialogs: v.dialogs || [] }
        }
        onLoadFailed: tb.plugin = ({ modules: [], menus: ({}), sizes: ({}), levels: [], today: [], dialogs: [] })
    }
    // The files' order: a plugin's module goes right of the one its "after" names, or left of its "before" (at the right
    // end without either). Either can be a list: the first name in the bar counts (Home Assistant: before Deck, or before
    // Claude without Deck). Plugins after (or before) the same module keep the folders' order (Ferry, then Tailscale, after
    // System), as they were in modules.jsonc.
    function withPlugins(list) {
        const out = list.slice()
        const names = v => Array.isArray(v) ? v : (v ? [v] : [])
        const place = (m, key) => {      // { i: index, n: name } of the first of its names in the bar, or null
            for (const n of names(m[key])) {
                const i = out.findIndex(o => o.name === n)
                if (i >= 0) return { i: i, n: n }
            }
            return null
        }
        for (const m of plugin.modules) {
            const a = place(m, "after"), b = a ? null : place(m, "before")
            if (a) {
                let i = a.i
                while (i + 1 < out.length && names(out[i + 1].after).indexOf(a.n) >= 0) i++
                out.splice(i + 1, 0, m)
            } else if (b) out.splice(b.i, 0, m)   // right of the earlier folders' modules before the same one
            else out.push(m)
        }
        return out
    }
    // In your order (Items: Ctrl+arrows, or ⌘+drag in the bar). A module not in it (a new one) goes right of the one
    // before it in the files that is (claude2 beside claude, #3038), or else to the right end in the files' order.
    // A module whose optional part isn't installed ("needs") isn't listed at all. One with "first" stays at the left end
    // whatever the order: it comes and goes (the microphone and camera in use), and there it doesn't shift the others.
    readonly property var allModules: {
        const def = localModules.concat(withPlugins(publicModules)).filter(m => !m.needs || Plugins.has(m.needs))
        const key = m => {
            const base = m.first ? -1e6 : 0, at = def.indexOf(m), i = items.order.indexOf(m.name)
            if (i >= 0) return base + i
            for (let j = at - 1; j >= 0; j--) {
                const k = items.order.indexOf(def[j].name)
                if (k >= 0) return base + k + 0.5 + at / 1e4   // several new ones after the same keep the files' order
            }
            return base + items.order.length + at
        }
        return def.slice().sort((a, b) => key(a) - key(b))
    }
    // The ones shown: a module turned off isn't run at all
    readonly property var modules: allModules.filter(m => hidden.indexOf(m.name) < 0)
    readonly property var hidden: items.hidden
    property var items: ({ hidden: [], order: [] })
    NdSettings {
        id: barSettings
        area: "bar"
        // Only a real change: the same lists again would rebuild the launcher's list and lose its selection (bar.json
        // changes with the bar's look too, bar-style's keys)
        onValuesChanged: {
            const n = { hidden: values.hidden || [], order: values.order || [] }
            if (JSON.stringify(n) !== JSON.stringify(tb.items)) tb.items = n
        }
    }
    // Shown at once here, then saved (the file watch brings the same lists back). Written in-process, in order: a bash
    // per save shared one .tmp, and with Ctrl+arrow held an older write could land last and the watch bring it back (#4762)
    function saveItems(n) {
        items = n
        barSettings.set({ hidden: n.hidden, order: n.order })
    }
    function setHidden(name, off) {
        saveItems({ hidden: items.hidden.filter(n => n !== name).concat(off ? [name] : []), order: items.order })
    }
    // Moves a module one place left (-1) or right (+1); returns its new index in allModules
    function move(name, dir) {
        const names = allModules.map(m => m.name)
        const i = names.indexOf(name), j = i + dir
        if (i < 0 || j < 0 || j >= names.length) return i
        names[i] = names[j]; names[j] = name
        saveItems({ hidden: items.hidden, order: names })
        return j
    }
    // The shown modules in a new order (⌘+drag in the bar); the hidden ones keep their places between them
    function reorder(shown) {
        if (shown.length !== modules.length) return
        let k = 0
        const names = allModules.map(m => hidden.indexOf(m.name) < 0 ? shown[k++] : m.name)
        if (names.join() !== allModules.map(m => m.name).join()) saveItems({ hidden: items.hidden, order: names })
    }
    // Names and glyphs for the launcher's list; a module can give its own "label" and "glyph" in modules.jsonc
    readonly property var moduleLabels: ({ claude: ["Claude", "bot"], claude2: ["Claude, second account", "bot"], askclaude: ["Ask Claude (when not in the bottom bar)", "bot"], system: ["CPU and memory", "cpu"],
                                           bluetooth: ["Bluetooth", "bluetooth"], wifi: ["Wi-Fi", "wifi"],
                                           volume: ["Volume", "volume-2"], headphones: ["Headphones", "headphones"], display: ["Display", "monitor"], battery: ["Battery", "battery-medium"],
                                           calendar: ["Date and time", "clock"], notifications: ["Notifications", "menu"],
                                           microphone: ["Microphone in use", "mic"], camera: ["Camera in use", "video"] })
    function moduleLabel(m) { return m.label || (moduleLabels[m.name] || [])[0] || m.name.charAt(0).toUpperCase() + m.name.slice(1) }
    function moduleGlyph(m) { return m.glyph || (moduleLabels[m.name] || [])[1] || "panel-top" }
    function parseJsonc(t) {
        try { return JSON.parse(t.split("\n").filter(l => !/^\s*\/\//.test(l)).join("\n")) } catch (e) { return null }
    }
    FileView {
        path: tb.dir + "/modules.jsonc"; watchChanges: true; onFileChanged: reload()
        onLoaded: tb.publicModules = tb.parseJsonc(text()) || tb.publicModules
    }
    FileView {
        path: tb.dir + "/local.modules.jsonc"; watchChanges: true; onFileChanged: reload(); printErrors: false   // optional (an overlay)
        onLoaded: tb.localModules = tb.parseJsonc(text()) || tb.localModules
        onLoadFailed: tb.localModules = []
    }
}
