import QtQuick
import Quickshell
import Quickshell.Io

// Printing (Dashboard #3687): the menu of the top bar's printer, which shows only while a job waits or prints or a
// printer has stopped (topbar/scripts/status printers). The printer and its state in the header, what is wrong with it
// (out of paper, a jam) as notes, the jobs with × to cancel one, and Settings › Printers for the rest.
// Everything comes from the state file nightdrive-printers.service writes (config/printers/service.py), watched, so
// the menu follows CUPS without a command of its own; only Cancel runs `nightdrive printers cancel`.
Column {
    id: m
    width: parent ? parent.width : 320
    spacing: 8
    signal close()

    readonly property string nd: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    property var st: null              // printers.json: {printers, jobs, default, error, …}
    property var canceling: ({})       // job id -> true while its cancel runs (the row dims until the job is gone)
    property string cancelError: ""

    FileView {
        path: (Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache") + "/nightdrive/printers.json"
        watchChanges: true; printErrors: false
        onFileChanged: reload()
        onLoaded: { try { m.st = JSON.parse(text()) } catch (e) { /* half written: the next change brings it whole */ } }
        onLoadFailed: m.st = null
    }

    // CUPS hears nothing from an idle printer, so a problem fixed there (paper put in) would stay in the state file:
    // the service reads the printers again as this opens (its SIGUSR1, service.py). Its main process alone: USR1
    // would end an ipptool it is running.
    function reread() {
        Quickshell.execDetached(["systemctl", "--user", "kill", "--kill-whom=main", "--signal=USR1", "nightdrive-printers.service"])
    }
    Component.onCompleted: reread()   // the bar loads the menu each time it opens

    readonly property var jobs: st ? st.jobs || [] : []
    readonly property var printers: st ? st.printers || [] : []
    function printerOf(name) { return printers.find(p => p.name === name) || null }
    // printer-info is the short name print dialogs show (HP LaserJet M209dw); the mDNS name adds its serial
    function shown(p) { return p ? p.info || p.dnssd_name || p.name : "" }
    function bad(p) { return p.state === "stopped" || (p.reasons || []).some(r => r.severity === "error") }

    // The printer the header is about: the first job's, else one that has stopped, else the default
    readonly property var printer: {
        const busy = jobs.length ? printerOf(jobs[0].printer) : null
        return busy || printers.find(bad) || printerOf(st ? st.default : "") || printers[0] || null
    }
    // Printers other than the header's that jobs go to: their name goes in each job's row
    readonly property bool several: jobs.some(j => !printer || j.printer !== printer.name)

    function stateText(p) {
        if (!p) return ""
        // A printer that has just woken up may still say idle while its job is already going
        if (jobs.some(j => j.printer === p.name && j.state === "printing")) return "Printing"
        if (p.state === "idle" && bad(p)) return "Needs attention"   // idle, but it won't print (a jam, a door open)
        return { idle: "Ready", printing: "Printing", stopped: "Stopped", unreachable: "Not answering" }[p.state] || p.state
    }
    function jobText(j) {
        const pages = j.pages > 0 ? j.pages + " printed" : ""   // job-impressions-completed: pages done so far
        const what = { pending: "Waiting", held: "On hold", printing: "Printing", stopped: "Stopped" }[j.state] || j.state
        const where = several ? shown(printerOf(j.printer)) || j.printer : ""
        return [what, pages, where].filter(s => s).join(" · ")
    }

    function cancel(ids) {
        const c = Object.assign({}, canceling)
        ids.forEach(id => c[id] = true)
        canceling = c
        cancelError = ""
        cancelProc.run([nd, "printers", "cancel"].concat(ids.length === 1 ? [String(ids[0])] : ["--all"]).concat(["--json"]), ids)
    }
    // One at a time, in order: a Process set running again while it runs does nothing, so a second × within a second
    // was dropped and its row said "Canceling…" for good (#4762)
    ShQueue {
        id: cancelProc
        mergeStderr: false   // JSON on stdout
        // The service sees CUPS's event and writes the file, which drops the job; an error is the person's to read
        onDone: (ids, text) => {
            let j = null
            try { j = JSON.parse(text) } catch (e) {}
            if (j && !j.error) { if (!busy) settle.restart(); return }
            m.cancelError = j ? j.error : "Couldn't cancel: nightdrive printers didn't answer"
            const c = Object.assign({}, m.canceling)
            ids.forEach(id => delete c[id])
            m.canceling = c
        }
    }
    // A cancel that succeeded but left its job (CUPS had finished it meanwhile, or won't drop it) shows the job again
    // rather than "Canceling…" until the menu closes
    Timer { id: settle; interval: 5000; onTriggered: if (!cancelProc.busy) m.canceling = ({}) }

    MenuHeader {
        width: parent.width
        title: m.printer ? m.shown(m.printer) : "Printing"
        subtitle: m.stateText(m.printer)
    }

    // What the printer says is wrong (errors red, warnings orange; reports are only news), then CUPS's own words
    // when it has stopped without a reason we know
    Repeater {
        model: m.printer ? (m.printer.reasons || []).filter(r => r.severity !== "report") : []
        delegate: MenuNote {
            required property var modelData
            width: m.width
            variant: modelData.severity === "error" ? "danger" : "warning"
            text: modelData.text
        }
    }
    MenuNote {
        width: parent.width
        variant: "danger"
        text: m.printer && m.printer.state === "stopped" && !(m.printer.reasons || []).some(r => r.severity === "error")
              ? m.printer.message || "The printer has stopped" : ""
    }

    Column {
        width: parent.width
        spacing: 2
        Repeater {
            model: m.jobs
            delegate: MenuRow {
                required property var modelData
                width: parent.width
                icon: modelData.state === "printing" ? "printer" : "file-text"
                label: modelData.title || "Job " + modelData.id
                detail: m.canceling[modelData.id] ? "Canceling…" : m.jobText(modelData)
                danger: modelData.state === "stopped"
                hoverCheckIcon: m.canceling[modelData.id] ? "" : "x"
                onClicked: if (!m.canceling[modelData.id]) m.cancel([modelData.id])
            }
        }
    }

    MenuNote { width: parent.width; variant: "danger"; text: m.cancelError }
    // The service couldn't read CUPS, or isn't running: then the menu may be out of date
    MenuNote {
        width: parent.width
        variant: "warning"
        text: !m.st ? "Printing's service isn't running (nightdrive-printers.service), so this may be out of date."
            : m.st.error ? m.st.error : ""
    }

    MenuButton {
        gap: 10
        visible: m.jobs.length > 1
        icon: "circle-x"
        label: "Cancel all jobs"
        danger: true
        onClicked: m.cancel(m.jobs.map(j => j.id))
    }
    MenuButton {
        gap: m.jobs.length > 1 ? 0 : 10
        icon: "settings"
        label: "Printer settings…"
        onClicked: { Quickshell.execDetached(["qs", "ipc", "call", "launcher", "openLevel", "printers"]); m.close() }
    }
}
