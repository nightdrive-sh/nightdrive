import QtQuick
import Quickshell
import Quickshell.Io
import "Groups.js" as Groups
import "Page.js" as Page

// The window's side of bin/nighthome (lib/cli.py): the rooms as saved, each light's state live from `nighthome watch`
// (the other things' in Things.qml), and the calls that switch lights or change the rooms. A light switched shows its new state at once (pending), until
// Home Assistant's own comes back through the watch.
QtObject {
    id: root
    readonly property string cmd: Quickshell.shellDir + "/../bin/nighthome"
    property var rooms: []
    property var types: ({})           // the kinds of block, type → { domains, many, flags, looks, label, glyph } (lib/blocks.py)
    property var looks: ({})           // a look → its name in the menus: { tile: "Tile", … }
    property var chipDomains: []       // what a chip under a page's title can show (lib/chips.py)
    property var palette: []           // the colours an icon can have, [{ name, color }] (lib/colours.py)
    property Things things: Things { cmd: root.cmd; onFailed: why => root.error = why }
    property bool loaded: false        // the rooms have come: until then none doesn't mean there are none
    property bool fresh: false         // the rooms were just made from Home Assistant's areas (the first start)
    property string error: ""          // a call that failed, for the page's note
    property string loadError: ""      // why the rooms haven't come: tried again every loadRetry ms until they do
    readonly property int loadRetry: 10000
    property var lights: ({})          // id → { id, name, state, on, bright, dimmable, group, members, warm, warmth, coloured, rgb }: shown, a switch's at once
    property var real: ({})            // id → the same as the watch last had it from Home Assistant
    property var gone: ({})            // ids Home Assistant has nothing of (removed or renamed there)
    property bool online: false
    property string offline: ""        // why the watch has no connection now

    // What the watch follows: everything on the pages. A change of the set starts it again, another edit doesn't
    readonly property string ids: Page.followed(types, rooms, chipDomains).join(" ")
    onIdsChanged: if (loaded) restartWatch()
    onLoadedChanged: if (loaded) restartWatch()

    // The first start's suggestion is saved here (rooms keep); a failure (Home Assistant away, 1Password locked, no areas)
    // saves nothing, says why and tries again, so the window comes right by itself once it can
    function load() {
        run(["rooms", "keep"], text => { loadError = ""; took(text) },
            why => { loadError = why; error = ""; loadTimer.start() })
    }
    property Timer loadTimer: Timer { interval: root.loadRetry; onTriggered: if (!root.loaded) root.load() }
    property string held: "[]"         // rooms, as text
    // Changed outside this window (Claude, another window, a terminal, a sync): the rooms are read again, after the edits
    // under way. The file holds the Home Assistant plugin's pins too, and this window's own edits land there: took() sees
    // whether the rooms are others
    property FileView file: FileView {
        path: Quickshell.env("HOME") + "/.config/nightdrive/settings/home.json"
        watchChanges: true
        printErrors: false
        onFileChanged: { reload(); reread.restart() }
    }
    property Timer reread: Timer { interval: 150; onTriggered: if (root.loaded) root.run(["rooms"], text => root.took(text)) }
    function took(text) {
        try {
            const d = JSON.parse(text)
            types = d.types || {}
            looks = d.looks || {}
            chipDomains = d.chips || []
            palette = d.palette || []
            things.trusted = d.trusted || []
            // Only a real change: the same rooms again would build the page anew under the user's hand
            const now = JSON.stringify(d.rooms || [])
            if (now !== held) { held = now; rooms = d.rooms || [] }
            if (d.new) fresh = true
            loaded = true
            return d
        } catch (e) { error = "nighthome: " + text; return {} }
    }

    // The name the window shows: the user's own, else Home Assistant's with the room's name off its start ("Keittiö
    // Ikkuna" in Keittiö is "Ikkuna"); a group named as the room is its All lights
    function nameOf(room, entry) {
        if (entry.name) return entry.name
        const l = lights[entry.id] || things.states[entry.id]
        const full = l ? l.name : entry.id.replace(/^[a-z_]+\./, "").replace(/_/g, " ")
        const rn = room.name.toLowerCase(), fn = full.toLowerCase()
        if (fn === rn) return l && l.group ? "All lights" : full
        if (fn.startsWith(rn + " ")) { const rest = full.slice(room.name.length + 1); return rest.charAt(0).toUpperCase() + rest.slice(1) }
        return full
    }
    // A block's, one of a kind this Home doesn't know too
    function blockName(room, b) {
        if (b.type === "lights") return b.name || (b.entities ? "Lights" : "All lights")
        return Page.known(types, b) ? nameOf(room, { id: b.entity, name: b.name }) : b.name || b.type
    }
    // A room's icon's colour as "#rrggbb"; "" for none, and for one this Home doesn't know
    function tintOf(room) { const p = palette.find(p => p.name === room.colour); return p ? p.color : "" }
    // A group's is worked out from its lights (Groups.js)
    function stateOf(id) { return Groups.shown(lights, id) }
    function onCount(room) { return room.lights.filter(l => { const s = stateOf(l.id); return s && s.on }).length }

    // Shown at once (a group's lights too), then Home Assistant's own through the watch
    function setLocal(ids, on, bright) {
        const next = Object.assign({}, lights)
        for (const id of Groups.reached(lights, ids)) {
            const l = next[id]
            if (!l || l.state === "unavailable") continue
            next[id] = Object.assign({}, l, { on: on, state: on ? "on" : "off",
                                              bright: on ? (bright !== undefined ? bright : (l.bright || 1)) : 0 })
        }
        lights = next
    }
    function switchLights(ids, on) {
        ids = ids.filter(id => lights[id] && lights[id].state !== "unavailable")
        if (!ids.length) return
        setLocal(ids, on)
        act([on ? "on" : "off"].concat(ids), ids)
    }
    function toggle(id) { const l = stateOf(id); if (l) switchLights([id], !l.on) }
    function setBright(ids, pct) {
        ids = ids.filter(id => lights[id] && lights[id].state !== "unavailable")
        if (!ids.length) return
        pct = Math.max(0, Math.min(100, Math.round(pct)))
        setLocal(ids, pct > 0, pct / 100)
        act(["bright", String(pct)].concat(ids), ids)
    }
    function roomOn(room) { return onCount(room) > 0 }
    function switchRoom(room) { switchLights(room.lights.map(l => l.id), !roomOn(room)) }

    // A light's colour ([r, g, b]) or warmth (kelvin), which turns it on
    function setTint(id, rgb, kelvin) {
        if (!lights[id] || lights[id].state === "unavailable") return
        setLocal([id], true)
        const next = Object.assign({}, lights)
        for (const m of Groups.reached(lights, [id]))
            if (next[m]) next[m] = Object.assign({}, next[m], rgb ? { rgb: rgb, warmth: null } : { warmth: kelvin, rgb: null })
        lights = next
        act(["do", id].concat(rgb ? ["colour", rgb.map(v => ("0" + Math.round(v).toString(16)).slice(-2)).join("")]
                                  : ["warmth", String(Math.round(kelvin))]), [id])
    }

    // An edit of the rooms, as `nighthome` takes it (lib/edits.py: ["block", "rename", …]): each prints the rooms as saved
    // after it. done: gets the id of what it added, and of the change itself (lib/history.py), 0 when it changed nothing
    function edit(args, done) { run(args, text => { const d = took(text); if (done) done(d.added || "", d.version || 0) }) }
    // A change taken back (or made again): the last one, or the one whose id is given. done: gets { id, what, rooms }, a
    // refusal goes to failed (changed since, nothing left)
    function turn(back, version, done, failed) {
        run(["layout", back ? "back" : "again"].concat(version ? [String(version)] : []),
            text => { const d = took(text); if (d.turned) done(d.turned) }, why => failed(why.replace(/^nighthome: /, "")))
    }

    // Everything a page can show, for the Add menu: [{ id, name, area, domain, type, detail, on }]
    property var all: []
    function loadAll(done) { allDone = done || null; if (!lister.running) lister.running = true }
    property var allDone: null
    property Process lister: Process {
        command: [root.cmd, "devices"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { root.all = JSON.parse(text) } catch (e) { root.all = [] }
                if (root.allDone) { const d = root.allDone; root.allDone = null; d() }
            }
        }
        stderr: StdioCollector { onStreamFinished: if (text.trim()) root.error = text.trim() }
    }

    // The rooms' edits, one at a time in order: each answers with the rooms, and the next starts from those
    property var queue: []
    function run(args, done, failed) {
        queue = queue.concat([{ args: args, done: done, failed: failed }])
        next()
    }
    function next() {
        if (caller.running || queue.length === 0) return
        const job = queue[0]
        queue = queue.slice(1)
        caller.done = job.done || null
        caller.failed = job.failed || null
        caller.command = [cmd].concat(job.args)
        caller.running = true
    }
    property Process caller: Process {
        property var done: null
        property var failed: null
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            const why = err.text.trim() || ("nighthome failed (" + code + ")")
            if (code !== 0) { if (failed) failed(why); else root.error = why }
            else if (done) done(out.text)
            root.next()
        }
    }

    // Switching lights, apart from the edits so a slider isn't held up behind them. A brightness dragged sends many:
    // one waiting for the same lights is replaced by the newest, so only the last of a drag waits
    property var acts: []
    function act(args, ids) {
        const key = args[0] === "bright" ? "bright " + args.slice(2).join(" ") : args[0] === "do" ? args.slice(0, 3).join(" ") : ""
        const kept = key ? acts.filter(a => a.key !== key) : acts
        acts = kept.concat([{ args: args, key: key, ids: ids }])
        nextAct()
    }
    function nextAct() {
        if (actor.running || acts.length === 0) return
        actor.command = [cmd].concat(acts[0].args)
        actor.ids = acts[0].ids
        acts = acts.slice(1)
        actor.running = true
    }
    // A switch that failed shows what Home Assistant last said again: the watch prints a light only when it changes
    function revert(ids) {
        const next = Object.assign({}, lights)
        for (const id of Groups.reached(lights, ids)) if (real[id]) next[id] = real[id]
        lights = next
    }
    property Process actor: Process {
        property var ids: []
        stderr: StdioCollector { id: actErr }
        onExited: code => {
            if (code !== 0) { root.error = actErr.text.trim() || ("nighthome failed (" + code + ")"); root.revert(ids) }
            root.nextAct()
        }
    }

    // The watch: a JSON line per change (lib/watch.py)
    // A running one is stopped first and started again once it has gone (onExited): running false and true in one go
    // would leave the old one running
    function restartWatch() {
        retry.stop()
        if (watcher.running) { watcher.again = true; watcher.running = false; return }
        watcher.command = [cmd, "watch"].concat(ids ? ids.split(" ") : [])
        watcher.running = true
    }
    property Process watcher: Process {
        property bool again: false
        stdout: SplitParser {
            onRead: line => {
                let m
                try { m = JSON.parse(line) } catch (e) { return }
                if (m.type === "light") {
                    const next = Object.assign({}, root.lights); next[m.id] = m; root.lights = next
                    const r = Object.assign({}, root.real); r[m.id] = m; root.real = r
                    if (root.gone[m.id]) { const g = Object.assign({}, root.gone); delete g[m.id]; root.gone = g }
                } else if (m.type === "thing") {
                    root.things.take(m)
                    if (root.gone[m.id]) { const g = Object.assign({}, root.gone); delete g[m.id]; root.gone = g }
                } else if (m.type === "gone") {
                    const g = Object.assign({}, root.gone); g[m.id] = true; root.gone = g
                } else if (m.type === "status") {
                    if (m.online && !root.online) root.things.daily.back()
                    root.online = m.online
                    root.offline = m.online ? "" : (m.error || "Home Assistant doesn't answer")
                }
            }
        }
        // It only ends when stopped, or on a failure before its first line (a broken install): said, and tried again
        onExited: code => {
            if (again) { again = false; root.restartWatch(); return }
            if (root.loaded) { root.online = false; root.offline = "nighthome watch ended (" + code + ")"; retry.start() }
        }
    }
    property Timer retry: Timer { interval: 10000; onTriggered: root.restartWatch() }
}
