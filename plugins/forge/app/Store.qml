import QtQuick
import Quickshell
import qs.kit

// What the window shows, as nightforge gives it: the library (`list --json`, the latest added first), the printer
// (`status --json`) and the materials. Changes go through act(), one after another, and the library is read again after
// each; one made elsewhere (a shell, Claude) shows within a few seconds. The open print's choices are Draft.qml's.
Item {
    id: store
    // The plugin's own command, by its path: the compositor's PATH may not have ~/.local/bin
    readonly property var command: [Quickshell.shellDir + "/../bin/nightforge"]
    readonly property string failure: "nightforge didn't answer."

    // --- The library ---
    property var prints: []
    property bool loaded: false
    property string error: ""
    property string query: ""
    // The library's rows: a group's parts as one row where its latest part is (#5455), and in a group opened, only its
    // parts; a search finds the parts themselves, a group's too, each row saying its group
    property string group: ""                   // the group open, "" for the library
    readonly property var shown: {
        const words = query.toLowerCase().split(/\s+/).filter(w => w)
        if (words.length)
            return prints.filter(p => words.every(w => (p.name + " " + p.model + " " + p.material + " " + (p.group || "")).toLowerCase().indexOf(w) >= 0))
        if (group) return prints.filter(p => p.group === group)
        const out = [], seen = {}
        for (const p of prints) {
            if (!p.group) out.push(p)
            else if (!seen[p.group]) { seen[p.group] = true; out.push(groupRow(p.group)) }
        }
        return out
    }
    readonly property var groupNames: { const seen = []; for (const p of prints) if (p.group && seen.indexOf(p.group) < 0) seen.push(p.group); return seen }
    // A group's row: its parts, how many have come out, the time they all take (those not sliced yet left out)
    function groupRow(name) {
        const parts = prints.filter(p => p.group === name)
        const timed = parts.filter(p => p.estimate)
        return { id: "group:" + name, kind: "group", name: name, parts: parts,
                 printed: parts.filter(p => p.printed || p.on_plate && p.on_plate.result === "done").length,
                 seconds: timed.length ? timed.reduce((n, p) => n + p.estimate.seconds, 0) : null, unsliced: parts.length - timed.length }
    }
    function openGroup(name) { query = ""; group = name; place = 0; const first = shown[0]; if (first) picked = first.id }
    // A print to show in the library: in its group's list when it is in one, unless a search shows it
    function show(id) { const p = find(id); if (p && !query) group = p.group || ""; picked = id }
    function closeGroup() { if (!group) return; const was = group; group = ""; picked = "group:" + was }
    // The open group renamed: its parts here at once, so the list doesn't empty until the library is read again
    function renamedGroup(was, now) {
        prints = prints.map(p => p.group === was ? Object.assign({}, p, { group: now }) : p)
        if (group === was) group = now
        if (picked === "group:" + was) picked = "group:" + now
    }
    // A group to open once the library has been read with it: one a split just made (#5490)
    property string groupNext: ""
    // The open group taken apart or emptied (a shell, Claude): back to the library
    onPrintsChanged: {
        if (groupNext && prints.some(p => p.group === groupNext)) { const g = groupNext; groupNext = ""; openGroup(g) }
        if (group && !prints.some(p => p.group === group)) group = ""
    }
    property string picked: ""                  // a print's id (its folder)
    readonly property int index: shown.findIndex(p => p.id === picked)
    readonly property var current: index >= 0 ? shown[index] : null
    // A print just added or changed, before the library is read again: its page opens on it at once
    function keepRow(p) { prints = find(p.id) ? prints.map(x => x.id === p.id ? Object.assign({}, x, p) : x) : [p].concat(prints) }
    function find(id) { return prints.find(p => p.id === id) || null }
    function pickAt(i) { if (shown.length) picked = shown[Math.max(0, Math.min(shown.length - 1, i))].id }
    // The picked one gone from the list (trashed, or not of the search): the one in its place, a search's first. By
    // shown itself, as index may not have followed it yet
    property int place: 0
    onIndexChanged: if (index >= 0) place = index
    onShownChanged: if (!shown.some(p => p.id === picked)) pickAt(place)
    function search(text) { place = 0; if (text) group = ""; query = text }

    // --- The printer ---
    property var printer: ({ state: "", busy: false, printer: "" })
    readonly property bool printing: printer.busy
    readonly property var waiting: printer.waiting || null      // the print that begins later: { id, name, start, ready, by … }
    // The bar's and the sidebar's word for it
    readonly property string printerWord: waiting && !printing ? "waits" : ({ unset: "not set up", offline: "offline", off: "off", idle: "idle", error: "error",
        paused: "paused", printing: Math.round(printer.progress || 0) + " %" })[printer.state] || ""

    // What the user said of a print that didn't come out right (`nightforge rate`)
    readonly property var flaws: ({ loose: "came loose", stringy: "stringy", overhangs: "rough overhangs", weak: "too weak",
        size: "wrong size", other: "not right" })

    property var materials: []                  // [{ id, name, nozzle, bed, changed, settings }] (lib/tuning.py's material_info)
    function materialName(id) { const m = materials.find(x => x.id === id); return m ? m.name : (id || "").toUpperCase() }

    // --- Words ---
    function duration(s) {
        if (s === null || s === undefined) return "?"
        const m = Math.max(1, Math.round(s / 60))
        return m < 60 ? m + " min" : Math.floor(m / 60) + " h" + (m % 60 ? " " + m % 60 + " min" : "")
    }
    function grams(g) { return g === null || g === undefined ? "?" : g < 1 ? "under 1 g" : Math.round(g) + " g" }
    // How a print of History ended (lib/printlog.py's state), for its badge (HistoryRow, PrintedList): a line never seen
    // to end is told as such, and one open that the printer isn't on (its end missed by the watch) too
    function ended(h) { return h.state === "running" && !(printing && printer.project === h.id) && printer.state !== "" ? "unknown" : h.state }
    function badge(h, c) {
        return ({ done: { text: "Done", tint: c.ok }, stopped: { text: "Stopped", tint: c.dim }, failed: { text: "Failed", tint: c.danger },
                  running: { text: "Printing", tint: c.primary }, unknown: { text: "Not known", tint: c.faint } })[ended(h)] || { text: "", tint: c.primary }
    }
    function parts(n) { return n === 1 ? "1 part" : n + " parts" }
    function copies(n) { return n === 1 ? "1 copy" : n + " copies" }
    // Claude's watch over a print (#4477): "3 times, 6.8k tokens"
    function looks(g) {
        const t = g.tokens || 0
        return (g.looks === 1 ? "once" : g.looks + " times") + ", " + (t >= 1000 ? (t / 1000).toFixed(1) + "k" : t) + " tokens"
    }
    // A print's copies, or how many models a plate has (#4585)
    function amount(p, n) { const m = p && p.parts ? p.parts.length : 0; return m ? m + (m === 1 ? " model" : " models") : copies(n) }
    function ready(s) { return when(Regional.now.getTime() + s * 1000) }    // follows the clock
    // A time ahead, in milliseconds: "07:00", with the weekday when it is a day or more away
    function when(ms) {
        const d = new Date(ms), time = Regional.format(d, "time")
        return ms - Regional.now.getTime() < 86400000 ? time : Regional.dayName(d.getDay(), true) + " " + time
    }

    // --- Reading: the same answer as the last one changes nothing, so a list being scrolled isn't made again ---
    property string listText: ""
    property string statusText: ""
    function refresh() {
        if (reader.job) { reader.again = true; return }
        reader.run(["list", "--json"], (d, error, text) => {
            store.error = error
            if (d && text !== listText) {
                listText = text
                prints = d
            }
            if (!error) loaded = true
            if (reader.again) { reader.again = false; refresh() }
        })
    }
    function readStatus() {
        if (!statusCli.job) statusCli.run(["status", "--json"], (d, error, text) => {
            if (d && text !== statusText) { statusText = text; printer = d }
        })
    }
    Timer { interval: 5000; repeat: true; running: true; onTriggered: store.refresh() }
    Timer { interval: store.printing ? 3000 : 5000; repeat: true; running: true; onTriggered: store.readStatus() }
    Component.onCompleted: {
        refresh()
        readStatus()
        readMaterials()
    }
    // Again after a material's values change (MaterialPanel, Claude's defaults): their rows show the user's own
    function readMaterials() { materialsCli.run(["materials", "--json"], d => { if (d) store.materials = d }) }

    // --- Changing: then gets the command's answer; a failure comes out as failed, in the command's own words; input
    // goes to its stdin (the API key); own: true when otherwise says the failure itself, so it isn't told twice ---
    signal failed(string text)
    readonly property bool busy: changer.job !== null
    // --json goes before a "--", after which every word is a positional value: a name that starts with "-" (#4790)
    function act(args, then, otherwise, input, own) {
        const end = args.indexOf("--")
        const words = end < 0 ? args.concat(["--json"]) : args.slice(0, end).concat(["--json"], args.slice(end))
        changer.run(words, (d, error) => {
            if (error) { if (!own || !own()) failed(clean(error)); if (otherwise) otherwise(clean(error)) }
            else if (then) then(d)
            refresh()
        }, input)
    }
    // "nightforge: the printer is busy" → "The printer is busy"
    function clean(e) { const t = e.replace(/^nightforge: /, ""); return t.charAt(0).toUpperCase() + t.slice(1) }

    AppCli { id: reader; property bool again: false; command: store.command; failure: store.failure }
    AppCli { id: statusCli; command: store.command; failure: store.failure }
    AppCli { id: changer; command: store.command; failure: store.failure }
    AppCli { id: materialsCli; command: store.command; failure: store.failure }
}
