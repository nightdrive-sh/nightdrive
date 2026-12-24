import QtQuick
import Quickshell
import Quickshell.Io
import qs
import qs.kit

// The printers on this network with their state and toner or ink, the default one (remembered for this Wi-Fi), the jobs and
// a test page (#3686). What shows is nightdrive-printers.service's state file (config/printers/service.py), which the
// service rewrites whenever CUPS, Avahi or the Wi-Fi change, so it follows without polling; what it does is `nightdrive
// printers`. Without the file (the service never ran), the command is asked once instead.
Scope {
    id: p
    readonly property string nd: Quickshell.env("HOME") + "/.local/bin/nightdrive"
    readonly property string statePath: (Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME") + "/.cache") + "/nightdrive/printers.json"
    // printers.json: {network: {ssid}, printers: [as `printers list --json`], default, chosen, remembered, jobs, error}
    property var st: ({})
    property bool fileOk: false
    readonly property bool seen: st.printers !== undefined
    readonly property bool looking: !fileOk && asker.running
    readonly property var printers: st.printers || []
    readonly property var jobs: st.jobs || []
    readonly property string ssid: (st.network || {}).ssid || ""
    property string busy: ""        // the printer being made the default
    property var canceling: []      // jobs cancelled here, shown so until the state file drops them
    property string message: ""     // the last command's error
    signal changing()               // something that shows is about to change
    // The default printer, when it's here
    readonly property var chosen: printers.find(x => x.default) || null

    // As it opens
    function read() {
        message = ""
        if (fileOk) reread(); else if (!asker.running) asker.running = true
    }
    // CUPS hears nothing from an idle printer, so a problem fixed there (paper put in) would stay in the state file:
    // the service reads the printers again as this opens (its SIGUSR1, service.py). Its main process alone: USR1
    // would end an ipptool it is running.
    function reread() {
        Quickshell.execDetached(["systemctl", "--user", "kill", "--kill-whom=main", "--signal=USR1", "nightdrive-printers.service"])
    }
    function makeDefault(name) {
        if (busy !== "") return
        changing(); busy = name
        run(["default", name])
    }
    function cancel(id) {
        if (canceling.indexOf(id) >= 0) return
        changing()
        canceling = canceling.concat([id])
        run(["cancel", String(id)])
    }
    function testPage(name) { run(["testpage", name]) }
    // Its answer is JSON on stdout; what it says to a person on stderr is the same again
    function run(args) { message = ""; writer.write(["bash", "-c", 'exec "$@" 2>/dev/null', "_", nd, "printers"].concat(args, ["--json"]), args[0]) }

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
    function problem(x) { return x.state === "unreachable" || x.state === "stopped" || (x.reasons || []).some(r => r.severity === "error") }
    // Its state, what is wrong and its supplies, each a few words
    function says(x) {
        const supplies = (x.supplies || []).filter(s => s.level !== null && s.level !== undefined)
        const anyLow = supplies.some(s => s.low)
        // A low supply says it with its level, so the printer's own "Toner low" would only repeat it
        const reasons = (x.reasons || []).filter(r => !(anyLow && /-low$/.test(r.reason))).map(r => r.text)
        return [stateWords[x.state] || x.state].concat(reasons, supplies.map(supplyText))
    }
    // Remembered for this Wi-Fi already
    function remembered(x) { return !!st.remembered && (st.remembered.name === x.name || st.remembered.uuid === x.uuid) }
    readonly property string noneSaid: "A printer that prints without a driver (IPP Everywhere, AirPrint) shows here once it's on and on the same network. Printers that need a driver aren't supported."
    readonly property var jobWords: ({ pending: "Waiting", held: "Held", printing: "Printing", stopped: "Stopped" })
    function jobName(j) { return j.title || "Job " + j.id }
    function jobSays(j) {
        return [jobWords[j.state] || "Waiting", nameOf(j.printer), j.created ? Regional.format(new Date(j.created * 1000), "time") : ""].filter(s => s)
    }

    // A cancelled job leaves the list once the service has heard of it from CUPS
    function settle() { canceling = canceling.filter(id => jobs.some(j => j.id === id)) }
    FileView {
        path: p.statePath; watchChanges: true; printErrors: false
        onFileChanged: reload()
        // Half written: the next change brings it whole
        onLoaded: { try { const v = JSON.parse(text()); p.changing(); p.st = v; p.fileOk = true; p.settle() } catch (e) {} }
        onLoadFailed: p.fileOk = false
    }
    // The command's answer when there is no state file: what the service would have written, minus the network
    Sh {
        id: asker
        script: 'nd="$HOME/.local/bin/nightdrive"; "$nd" printers list --json 2>/dev/null; echo "@@"; "$nd" printers jobs --json 2>/dev/null'
        onResult: text => {
            if (p.fileOk) return
            const parts = text.split("@@")
            let got = {}
            try { got.printers = JSON.parse(parts[0]) } catch (e) { got.error = parts[0].trim() || "nightdrive printers gave no answer" }
            try { got.jobs = JSON.parse(parts[1] || "[]") } catch (e) { got.jobs = [] }
            if (!Array.isArray(got.printers)) { got.error = (got.printers || {}).error || got.error; got.printers = [] }
            p.changing(); p.st = got; p.settle()
        }
    }
    // One at a time, in order: a cancel given while another runs isn't lost (#4755)
    Writes {
        id: writer
        name: "printers"
        onWritten: (what, text, code) => {
            p.changing()
            let out = {}
            try { out = JSON.parse(text) } catch (e) { out = { error: text.trim() || "nightdrive printers didn't answer" } }
            if (out.error) p.message = out.error
            if (out.error && what === "cancel") p.canceling = []    // it didn't go: the jobs are there as they were
            if (what === "default") p.busy = ""
            if (!p.fileOk) asker.reread()                           // no service to tell us: ask again
        }
    }
}
