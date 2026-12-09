import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit

// The launcher's Settings › Printers (Dashboard #3686): the printers on this network with their state and toner or ink,
// Enter making one the default (remembered for this Wi-Fi), and Printers › Jobs: the jobs waiting or printing, Delete
// (twice) cancelling one, and a test page. Launcher.qml asks it like its other Levels files (levels, titles, parents,
// items, activate, footer, entered, deleteSelected).
// What it shows is nightdrive-printers.service's state file (config/printers/service.py), which the service rewrites
// whenever CUPS, Avahi or the Wi-Fi change, so the rows follow without polling; what it does is `nightdrive printers`.
// Without the file (the service never ran), the command is asked once instead. A notification's Open queue opens
// printjobs (config/printers/notify.py).
Item {
    id: p
    property var launcher: null

    readonly property string nd: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property string statePath: (Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache") + "/nightdrive/printers.json"
    readonly property var levels: ["printers", "printjobs"]
    readonly property var titles: ({ printers: "Settings › Printers", printjobs: "Settings › Printers › Jobs" })
    readonly property var parents: ({ printers: "settings", printjobs: "printers" })
    readonly property string level: launcher ? launcher.level : ""
    readonly property bool armsItself: true   // the rows' armKey is for this file's second Enter or Delete

    // printers.json: {network: {ssid}, printers: [as `printers list --json`], default, chosen, remembered, jobs, error}
    property var st: ({})
    property bool fileOk: false
    readonly property var printers: st.printers || []
    readonly property var jobs: st.jobs || []
    readonly property string ssid: (st.network || {}).ssid || ""
    property string busy: ""        // the printer being made the default
    property var canceling: []      // jobs cancelled here, shown so until the state file drops them
    property string message: ""     // the last command's error

    // Settings' own row: the default printer, when it's here
    readonly property string summary: { const d = printers.find(x => x.default); return d ? label(d) : printers.length ? "" : "none here" }

    FileView {
        path: p.statePath; watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoaded: { try { p.sel(); p.st = JSON.parse(text()); p.fileOk = true; p.settle() } catch (e) {} }
        onLoadFailed: p.fileOk = false
    }
    // The command's answer when there is no state file: what the service would have written, minus the network
    Sh {
        id: readProc
        script: 'nd="$HOME/.local/bin/nightdrive"; "$nd" printers list --json 2>/dev/null; echo "@@"; "$nd" printers jobs --json 2>/dev/null'
        onResult: text => {
            if (p.fileOk) return
            const parts = text.split("@@")
            let got = {}
            try { got.printers = JSON.parse(parts[0]) } catch (e) { got.error = parts[0].trim() || "nightdrive printers gave no answer" }
            try { got.jobs = JSON.parse(parts[1] || "[]") } catch (e) { got.jobs = [] }
            if (!Array.isArray(got.printers)) { got.error = (got.printers || {}).error || got.error; got.printers = [] }
            p.sel(); p.st = got
        }
    }
    // One at a time, in order: a cancel given while another runs isn't lost (#4755)
    ShQueue {
        id: actProc
        mergeStderr: false   // its answer is JSON
        onDone: (job, text) => {
            p.sel()
            let out = {}
            try { out = JSON.parse(text) } catch (e) { out = { error: text.trim() || "nightdrive printers didn't answer" } }
            p.message = out.error || ""
            if (p.message) p.canceling = []   // it didn't go: the jobs are there as they were
            p.busy = ""
            if (!p.fileOk) readProc.running = true   // no service to tell us: ask again
        }
    }
    function run(args) { message = ""; actProc.run([nd, "printers"].concat(args, ["--json"])) }
    // A cancelled job leaves the list once the service has heard of it from CUPS
    function settle() { canceling = canceling.filter(id => jobs.some(j => j.id === id)) }

    function sel() { if (launcher) launcher.keepSelection() }
    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function opened() {}
    function shiftActivate(item) {}
    function entered(level) {
        if (levels.indexOf(level) < 0) return
        message = ""
        if (!fileOk && !readProc.running) readProc.running = true
        else if (level === "printers") reread()
    }
    // CUPS hears nothing from an idle printer, so a problem fixed there (paper put in) would stay in the state file:
    // the service reads the printers again as this opens (its SIGUSR1, service.py). Its main process alone: USR1
    // would end an ipptool it is running.
    function reread() {
        Quickshell.execDetached(["systemctl", "--user", "kill", "--kill-whom=main", "--signal=USR1", "nightdrive-printers.service"])
    }
    function footer(level, query) { return "" }   // each row has its own

    // ================= Words =================
    // A printer as a person knows it: the name it announces, which print dialogs show (cli.py's label)
    function label(x) { return x.dnssd_name || x.info || x.name }
    function nameOf(queue) { const x = printers.find(q => q.name === queue); return x ? label(x) : queue || "?" }
    readonly property var stateWords: ({ idle: "Ready", printing: "Printing", stopped: "Stopped", unreachable: "Not answering" })
    readonly property var colorWords: ({ "#000000": "Black", "#00FFFF": "Cyan", "#FF00FF": "Magenta", "#FFFF00": "Yellow" })
    function supplyText(s) {
        const what = (colorWords[(s.color || "").toUpperCase()] || "") + (s.type ? " " + s.type : "")
        // The HP says 0 % while it still prints well, so 0 reads as almost empty, not empty (alerts.py says it so too)
        const left = s.low ? (s.level > 0 ? s.level + " % left" : "almost empty") : s.level + " %"
        return (what.trim() || s.name) + ": " + left
    }
    function printerSub(x) {
        const supplies = (x.supplies || []).filter(s => s.level !== null && s.level !== undefined)
        const anyLow = supplies.some(s => s.low)
        // A low supply says it with its level, so the printer's own "Toner low" would only repeat it
        const reasons = (x.reasons || []).filter(r => !(anyLow && /-low$/.test(r.reason))).map(r => r.text)
        return [stateWords[x.state] || x.state].concat(reasons, supplies.map(supplyText)).join("  ·  ")
    }
    readonly property var jobWords: ({ pending: "Waiting", held: "Held", printing: "Printing", stopped: "Stopped" })
    function jobsWord(n) { return n === 1 ? "1 job" : n + " jobs" }

    // ================= Rows =================
    function items(level, q) {
        if (level === "printers") return { all: printerRows().map(row) }
        if (level === "printjobs") return { all: jobRows().map(row) }
        return []
    }
    function printerRows() {
        const r = [{ kind: "header", name: ssid ? "On " + ssid : "On this network" }]
        if (st.error) r.push({ kind: "note", name: st.error })
        if (printers.length === 0 && !st.error)
            r.push({ kind: "note", name: fileOk || !readProc.running ? "No printers on this network" : "Looking for printers…" },
                   { kind: "note", name: "A printer that prints without a driver (IPP Everywhere, AirPrint) shows here once it's on and on the same network. Printers that need a driver aren't supported." })
        const here = ssid ? " for " + ssid : ""
        for (const x of printers) {
            const problem = x.state === "unreachable" || x.state === "stopped" || (x.reasons || []).some(r => r.severity === "error")
            const rem = st.remembered && (st.remembered.name === x.name || st.remembered.uuid === x.uuid)
            r.push({ kind: "printer", key: x.name, name: label(x), glyph: problem ? "printer-x" : "printer", sub: printerSub(x),
                     dimmed: x.state === "unreachable", extra: (x.model || "") + " printer",
                     summary: busy === x.name ? "…" : x.default ? "default" : undefined,
                     footer: x.default && rem ? "The default" + here + "  ·  Enter: remember it again"
                           : "Enter: make it the default" + (ssid ? " (remembered" + here + ")" : "") })
        }
        if (message !== "") r.push({ kind: "note", name: message })
        if (printers.length > 0 || jobs.length > 0) {
            r.push({ kind: "header", name: "Printing" })
            r.push({ kind: "nav", name: "Jobs", glyph: "list-ordered", target: "printjobs", extra: "queue cancel test page",
                     summary: jobs.length ? jobsWord(jobs.length) : "none waiting" })
        }
        return r
    }
    function jobRows() {
        const r = [{ kind: "header", name: "Waiting and printing" }]
        if (jobs.length === 0) r.push({ kind: "note", name: "Nothing waiting to print" })
        for (const j of jobs) {
            const going = canceling.indexOf(j.id) >= 0
            const when = j.created ? Regional.format(new Date(j.created * 1000), "time") : ""
            r.push({ kind: "printjob", job: j.id, name: j.title || "Job " + j.id, glyph: j.state === "printing" ? "printer" : "file-text",
                     sub: [jobWords[j.state] || "Waiting",
                           nameOf(j.printer), when].filter(s => s).join("  ·  "),
                     summary: going ? "cancelling…" : j.pages ? j.pages + " p." : undefined, armKey: "printjob:" + j.id,
                     armHint: "Enter again to cancel it", footer: going ? "" : "Enter: cancel the job (asks first; ⌘⌫ too)" })
        }
        if (printers.length > 0) r.push({ kind: "header", name: "Test page" })
        for (const x of printers)
            r.push({ kind: "printtest", key: x.name, name: printers.length > 1 ? "Print a test page on " + label(x) : "Print a test page",
                     glyph: "file-check", armKey: "printtest:" + x.name, sub: printers.length > 1 ? undefined : label(x),
                     armHint: "Enter again to print it", footer: "Enter: print one page (asks first)" })
        if (message !== "") r.push({ kind: "note", name: message })
        return r
    }

    // ================= Keys =================
    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "printer") {
            if (busy !== "") return true
            sel(); busy = it.key
            run(["default", it.key])
            return true
        }
        if (it.kind === "printjob") { confirm(it, () => cancel(it.job)); return true }
        if (it.kind === "printtest") { confirm(it, () => run(["testpage", it.key])); return true }
        return false
    }
    // Delete or ⌘⌫ with an empty search: cancels the selected job, on the second press
    function deleteSelected() {
        const l = launcher
        if (l.level !== "printjobs" || l.query !== "") return false
        const it = l.results[l.selIndex]
        if (!it || it.kind !== "printjob") { l.shakeNow(); return true }
        confirm(it, () => cancel(it.job))
        return true
    }
    // Paper and others' jobs: the first press arms the row, the second does it
    function confirm(it, then) {
        sel()
        if (launcher.armed !== it.armKey) { launcher.armed = it.armKey; disarmTimer.restart(); return }
        launcher.armed = ""
        then()
    }
    function cancel(id) {
        if (canceling.indexOf(id) >= 0) return
        canceling = canceling.concat([id])
        run(["cancel", String(id)])
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (p.launcher) { p.sel(); p.launcher.armed = "" } }
}
