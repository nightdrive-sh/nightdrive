import QtQuick
import Quickshell
import "WebappClass.js" as WebappClass

// The launcher's apps and what it knows about them: the allow-listed and hidden ones (sync-apps), those whose program is
// gone, which have a window open (the green dot, ⌘Q's pulse), ⌃Enter's show / hide in Apps and ⌥Enter's start at
// login. State and processes only, apart from Launcher.qml's navigation and rows; the launcher reaches it as
// launcher.appState.
Item {
    id: root
    required property var launcher

    // Reference at startup: the app list only loads on first reference.
    // Once per id: Quickshell 0.2.1's ObjectModel.diffUpdate inserts an entry again, without removing its old row, when a
    // rescan reorders the list (several .desktop files written in a row), so Apps showed most apps twice until a restart.
    // Fixed upstream in 055e384 ("make diffUpdate handle reordering"); harmless to keep after that.
    property var apps: {
        const seen = {}
        return DesktopEntries.applications.values.filter(e => seen[e.id] ? false : (seen[e.id] = true))
    }
    property var syncHidden: []               // apps hidden by sync-apps: [{ path, name, icon, extra }]
    property var missingApps: ({})            // ids of entries whose program isn't installed (missing-apps.sh): left out

    // Re-read on every level change: an app hidden or installed meanwhile shows up at once
    function rescan() { hiddenProc.running = true; missingProc.running = true }
    // On every open: the window list, the background apps' list and the login apps
    function opened() { bgProc.running = true; bgAppsProc.running = true; autostartProc.running = true }
    function refreshWindows() { bgProc.running = true }
    function rereadBackground() { bgAppsProc.reread() }   // a change in Settings › Apps › In the background

    // App rows: with an empty query only allow-listed apps; when searching, also those hidden by sync-apps
    function appEntries(q) {
        const all = apps.filter(e => !e.noDisplay && !missingApps[appId({ entry: e })]).map(e => ({
            item: { kind: "app", name: e.name, icon: e.icon, entry: e, shown: true },
            text: e.name,
            extra: (e.genericName || "") + " " + (e.keywords || []).join(" ")
        }))
        if (q !== "") for (const h of syncHidden) if (!missingApps[appId({ path: h.path })]) all.push({ item: { kind: "app", name: h.name, icon: h.icon, path: h.path, shown: false }, text: h.name, extra: h.extra })
        // An app just moved with ⌃Enter: the two sources (DesktopEntries, hidden-apps.sh) update at different moments, so
        // until its new place shows up the row is kept from the snapshot, and its old place is left out
        const out = all.filter(a => { const p = pinPending[appId(a.item)]; return !p || p.shown === a.item.shown })
        for (const id in pinPending) {
            const p = pinPending[id]
            if (!out.some(a => appId(a.item) === id) && (p.shown || q !== "")) out.push({ item: p, text: p.name, extra: "" })
        }
        return out
    }

    // Background apps (⌘W hides them to special:bg, ⌘Q quits): app name -> window class regex, from hypr/scripts/background-apps
    // (hypr/background-apps, its .local file and Settings › Apps › In the background), the same list close-or-hide uses. An open app (also a hidden one) gets a green dot at the right end of its row.
    property var bgApps: ({})
    Sh {
        id: bgAppsProc   // re-read on every open, so an app added to the list works without restarting the shell
        command: [Quickshell.env("HOME") + "/.config/hypr/scripts/background-apps"]
        running: true
        onResult: text => {
            const m = {}
            for (const l of text.split("\n")) {
                const i = l.indexOf(" = ")
                if (i > 0 && !l.startsWith("#")) m[l.slice(0, i).trim()] = l.slice(i + 3).trim()
            }
            root.bgApps = m
        }
    }
    property var runningClasses: []    // classes of all open windows (lowercase)
    // Whether an app has a window open (on any workspace, also in the background): background apps by their class list (bgApps),
    // others by the .desktop file's StartupWMClass or id
    function appRunning(item) { return item.kind === "app" && (item.entry !== undefined || item.path !== undefined) && appClassRe(item) !== "" }
    // The window class regex of a running app (for quit-app --class), "" when it has no window open. A row hidden by
    // sync-apps has only the .desktop file's path: its id is the file name.
    function appClassRe(item) {
        const re = bgApps[item.name]
        if (re !== undefined) return runningClasses.some(c => new RegExp(re, "i").test(c)) ? re : ""
        const wm = WebappClass.plain(item.entry && item.entry.startupClass)
        const id = appId(item).replace(/\.desktop$/, "").toLowerCase()
        const c = [wm, id].filter(c => c !== "").map(c => runningClasses.find(r => WebappClass.plain(r) === c)).find(c => c)
        return c ? "^" + c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$" : ""
    }
    // Apps quit with ⌘Q: class regex -> when. Their green dot pulses until the app is gone (or 10 s: it asked about unsaved
    // work or refused), the window list is re-read often meanwhile.
    property var quitting: ({})
    readonly property bool anyQuitting: Object.keys(quitting).length > 0
    function quitPending(item) { const re = appClassRe(item); return re !== "" && quitting[re] !== undefined }
    onRunningClassesChanged: {
        if (!anyQuitting) return
        const left = {}
        for (const re in quitting)
            if (Date.now() - quitting[re] < 10000 && runningClasses.some(c => new RegExp(re, "i").test(c))) left[re] = quitting[re]
        quitting = left
    }
    Timer { interval: 300; repeat: true; running: root.anyQuitting; onTriggered: bgProc.running = true }
    Sh {
        id: bgProc
        script: 'hyprctl -j clients | jq -r \'.[].class\''
        onResult: text => { root.runningClasses = text.split("\n").filter(l => l !== "" && !l.startsWith("__")).map(l => l.toLowerCase()) }
    }
    Timer { interval: 1500; repeat: true; running: root.launcher.open; onTriggered: bgProc.running = true }
    // ⌃Enter on an app: the choice goes to the shared settings' apps.json ({id: "shown" or "hidden"}, hypr/scripts/ndsettings.py),
    // then sync-apps updates the overrides (fuzzel/sync-apps) and the list follows
    function appId(item) {
        const id = item.entry ? item.entry.id : item.path.split("/").pop()
        return id.endsWith(".desktop") ? id : id + ".desktop"
    }
    property var pinPending: ({})           // id -> the app's row in its new state, until both sources have caught up
    function togglePin(item) {
        launcher.keepSelection()
        const n = Object.assign({}, pinPending)
        n[appId(item)] = Object.assign({}, item, { shown: !item.shown })
        pinPending = n
        // queued: a second ⌃Enter while one is written waits its turn (#4755)
        pinProc.run(["bash", "-c", pinScript], null, { "ID": appId(item), "TO": item.shown ? "hidden" : "shown",
                                                       "ND": launcher.scripts + "/ndsettings.py" })
    }
    // A pending app is done once its new place is in the sources (and its old place is gone); the timer is a fallback
    function prunePins() {
        let changed = false
        const n = Object.assign({}, pinPending)
        for (const id in n) {
            const inApps = apps.some(e => !e.noDisplay && appId({ entry: e }) === id)
            const inHidden = syncHidden.some(h => appId({ path: h.path }) === id)
            if (n[id].shown ? inApps && !inHidden : inHidden && !inApps) { delete n[id]; changed = true }
        }
        if (changed) pinPending = n
    }
    onAppsChanged: prunePins()
    onSyncHiddenChanged: prunePins()
    Timer { id: pinSettle; interval: 5000; onTriggered: root.pinPending = ({}) }
    // The app's own key: other apps' keys are kept, and a pin on another machine merges with this one (docs/sync.md)
    readonly property string pinScript: 'python3 -I "$ND" set apps "$ID=$TO" && "$HOME/.config/fuzzel/sync-apps" >/dev/null'
    ShQueue {
        id: pinProc
        onDone: { hiddenProc.reread(); pinSettle.restart() }   // (prunePins runs when the lists change)
    }

    // Login apps (Settings › Apps › Startup, ⌥Enter on an app): hypr/scripts/autostart keeps the list and starts them at login
    property var autostartIds: []
    Sh {
        id: autostartProc
        command: [root.launcher.scripts + "/autostart", "list"]
        onResult: text => { if (!autostartQueue.busy) root.autostartIds = text.split("\n").filter(l => l !== "") }
    }
    function toggleAutostart(item) {
        launcher.keepSelection()
        const id = appId(item)
        autostartIds = autostartIds.indexOf(id) >= 0 ? autostartIds.filter(x => x !== id) : autostartIds.concat([id])   // shown at once
        autostartQueue.run([launcher.scripts + "/autostart", "toggle", id])   // one at a time: none is lost (#4755)
    }
    ShQueue {
        id: autostartQueue
        onDone: if (!busy) autostartProc.reread()   // read back once the last is written
    }

    // overrides marked by sync-apps → ids of hidden apps
    Sh {
        id: hiddenProc
        command: [Quickshell.env("HOME") + "/.config/quickshell/hidden-apps.sh"]
        onResult: text => {
            root.syncHidden = text.split("\n").filter(l => l.includes("|")).map(l => {
                const f = l.split("|")
                return { path: f[0], name: f[1], icon: f[2], extra: f[3] || "" }
            })
        }
    }

    // entries whose program is gone (a removed package's local copy or link) → ids to leave out of Apps
    Sh {
        id: missingProc
        command: [Quickshell.env("HOME") + "/.config/quickshell/missing-apps.sh"]
        onResult: text => {
            const m = {}
            for (const id of text.split("\n")) if (id) m[id] = true
            root.missingApps = m
        }
    }
}
