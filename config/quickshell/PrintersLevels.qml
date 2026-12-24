import QtQuick
import qs.prefs

// The launcher's Settings › Printers (Dashboard #3686): the printers on this network with their state and toner or ink,
// Enter making one the default (remembered for this Wi-Fi), and Printers › Jobs: the jobs waiting or printing, Delete
// (twice) cancelling one, and a test page. Launcher.qml asks it like its other Levels files (levels, titles, parents,
// items, activate, footer, entered, deleteSelected). What it shows and does is prefs/PrinterPrefs.qml's, which Settings'
// System page uses too. A notification's Open queue opens printjobs (config/printers/notify.py).
Item {
    id: p
    property var launcher: null

    readonly property var levels: ["printers", "printjobs"]
    readonly property var titles: ({ printers: "Settings › Printers", printjobs: "Settings › Printers › Jobs" })
    readonly property var parents: ({ printers: "settings", printjobs: "printers" })
    readonly property bool armsItself: true   // the rows' armKey is for this file's second Enter or Delete

    PrinterPrefs { id: prn; onChanging: p.sel() }
    // Settings' own row: the default printer, when it's here
    readonly property string summary: prn.chosen ? prn.label(prn.chosen) : prn.printers.length ? "" : "none here"

    function sel() { if (launcher) launcher.keepSelection() }
    function row(r) { return { item: r, text: r.kind === "header" || r.kind === "note" ? "" : r.name, extra: r.extra || "" } }
    function opened() {}
    function shiftActivate(item) {}
    function entered(level) { if (levels.indexOf(level) >= 0) prn.read() }
    function footer(level, query) { return "" }   // each row has its own
    function jobsWord(n) { return n === 1 ? "1 job" : n + " jobs" }

    // ================= Rows =================
    function items(level, q) {
        if (level === "printers") return { all: printerRows().map(row) }
        if (level === "printjobs") return { all: jobRows().map(row) }
        return []
    }
    function printerRows() {
        const r = [{ kind: "header", name: prn.ssid ? "On " + prn.ssid : "On this network" }]
        if (prn.st.error) r.push({ kind: "note", name: prn.st.error })
        if (prn.printers.length === 0 && !prn.st.error)
            r.push({ kind: "note", name: prn.looking ? "Looking for printers…" : "No printers on this network" },
                   { kind: "note", name: prn.noneSaid })
        const here = prn.ssid ? " for " + prn.ssid : ""
        for (const x of prn.printers) {
            r.push({ kind: "printer", key: x.name, name: prn.label(x), glyph: prn.problem(x) ? "printer-x" : "printer", sub: prn.says(x).join("  ·  "),
                     dimmed: x.state === "unreachable", extra: (x.model || "") + " printer",
                     summary: prn.busy === x.name ? "…" : x.default ? "default" : undefined,
                     footer: x.default && prn.remembered(x) ? "The default" + here + "  ·  Enter: remember it again"
                           : "Enter: make it the default" + (prn.ssid ? " (remembered" + here + ")" : "") })
        }
        if (prn.message !== "") r.push({ kind: "note", name: prn.message })
        if (prn.printers.length > 0 || prn.jobs.length > 0) {
            r.push({ kind: "header", name: "Printing" })
            r.push({ kind: "nav", name: "Jobs", glyph: "list-ordered", target: "printjobs", extra: "queue cancel test page",
                     summary: prn.jobs.length ? jobsWord(prn.jobs.length) : "none waiting" })
        }
        return r
    }
    function jobRows() {
        const r = [{ kind: "header", name: "Waiting and printing" }]
        if (prn.jobs.length === 0) r.push({ kind: "note", name: "Nothing waiting to print" })
        for (const j of prn.jobs) {
            const going = prn.canceling.indexOf(j.id) >= 0
            r.push({ kind: "printjob", job: j.id, name: prn.jobName(j), glyph: j.state === "printing" ? "printer" : "file-text",
                     sub: prn.jobSays(j).join("  ·  "),
                     summary: going ? "cancelling…" : j.pages ? j.pages + " p." : undefined, armKey: "printjob:" + j.id,
                     armHint: "Enter again to cancel it", footer: going ? "" : "Enter: cancel the job (asks first; ⌘⌫ too)" })
        }
        if (prn.printers.length > 0) r.push({ kind: "header", name: "Test page" })
        for (const x of prn.printers)
            r.push({ kind: "printtest", key: x.name, name: prn.printers.length > 1 ? "Print a test page on " + prn.label(x) : "Print a test page",
                     glyph: "file-check", armKey: "printtest:" + x.name, sub: prn.printers.length > 1 ? undefined : prn.label(x),
                     armHint: "Enter again to print it", footer: "Enter: print one page (asks first)" })
        if (prn.message !== "") r.push({ kind: "note", name: prn.message })
        return r
    }

    // ================= Keys =================
    // Enter on a row. Returns true when the row was one of ours.
    function activate(it) {
        if (it.kind === "printer") {
            prn.makeDefault(it.key)
            return true
        }
        if (it.kind === "printjob") { confirm(it, () => prn.cancel(it.job)); return true }
        if (it.kind === "printtest") { confirm(it, () => prn.testPage(it.key)); return true }
        return false
    }
    // Delete or ⌘⌫ with an empty search: cancels the selected job, on the second press
    function deleteSelected() {
        const l = launcher
        if (l.level !== "printjobs" || l.query !== "") return false
        const it = l.results[l.selIndex]
        if (!it || it.kind !== "printjob") { l.shakeNow(); return true }
        confirm(it, () => prn.cancel(it.job))
        return true
    }
    // Paper and others' jobs: the first press arms the row, the second does it
    function confirm(it, then) {
        sel()
        if (launcher.armed !== it.armKey) { launcher.armed = it.armKey; disarmTimer.restart(); return }
        launcher.armed = ""
        then()
    }
    Timer { id: disarmTimer; interval: 4000; onTriggered: if (p.launcher) { p.sel(); p.launcher.armed = "" } }
}
