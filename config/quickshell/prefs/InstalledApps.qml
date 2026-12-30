import QtQuick
import Quickshell
import qs

// The installed apps, as the launcher and Settings list them: DesktopEntries' own, and those fuzzel/sync-apps hides (or the
// user did, ⌃Enter in the launcher), which a search still finds. Those whose program is gone are left out.
Scope {
    id: r
    // Read at startup: the app list only loads on first reference.
    // Once per id: Quickshell 0.2.1's ObjectModel.diffUpdate inserts an entry again, without removing its old row, when a
    // rescan reorders the list (several .desktop files written in a row), so Apps showed most apps twice until a restart.
    // Fixed upstream in 055e384 ("make diffUpdate handle reordering"); harmless to keep after that.
    // Taken once a rescan is done, not as it goes: Quickshell removes an app found in two folders and adds it back as a new
    // entry, and tells of both, so for a moment the app wasn't there and a list lost its selected row with it (#6380)
    property var entries: []
    function take() {
        const seen = {}
        entries = DesktopEntries.applications.values.filter(e => seen[e.id] ? false : (seen[e.id] = true))
    }
    Component.onCompleted: take()
    Connections { target: DesktopEntries.applications; function onValuesChanged() { Qt.callLater(r.take) } }
    property var hidden: []                 // sync-apps' and the user's: [{ path, name, icon, startupClass, extra }]
    property var missing: ({})              // ids of entries whose program isn't installed (missing-apps.sh)
    readonly property string dir: Quickshell.env("HOME") + "/.config/quickshell"

    function fullId(id) { return id.endsWith(".desktop") ? id : id + ".desktop" }
    // [{ id (foo.desktop), name, icon, words, startupClass, hidden }] by name
    readonly property var list: {
        const own = entries.filter(e => !e.noDisplay).map(e => ({ id: fullId(e.id), name: e.name, icon: e.icon, hidden: false,
            words: (e.genericName || "") + " " + (e.keywords || []).join(" "), startupClass: e.startupClass || "" }))
        const has = {}
        for (const a of own) has[a.id] = true
        return own.concat(hidden.map(h => ({ id: h.path.split("/").pop(), name: h.name, icon: h.icon, hidden: true, words: h.extra, startupClass: h.startupClass }))
                .filter(h => !has[h.id]))
            .filter(a => !missing[a.id]).sort((a, b) => a.name.localeCompare(b.name))
    }

    function read() { hiddenProc.running = true; missingProc.running = true }
    function rereadHidden() { hiddenProc.reread() }

    // overrides marked by sync-apps → the hidden apps
    Sh {
        id: hiddenProc
        command: [r.dir + "/hidden-apps.sh"]
        onResult: text => {
            const n = text.split("\n").filter(l => l.includes("|")).map(l => {
                const f = l.split("|")
                return { path: f[0], name: f[1], icon: f[2], startupClass: f[3] || "", extra: f.slice(4).join("|") }
            })
            r.hidden = n
        }
    }
    // entries whose program is gone (a removed package's local copy or link)
    Sh {
        id: missingProc
        command: [r.dir + "/missing-apps.sh"]
        onResult: text => {
            const m = {}
            for (const id of text.split("\n")) if (id) m[id] = true
            r.missing = m
        }
    }
}
