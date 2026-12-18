import QtQuick
import Quickshell
import Quickshell.Io

// AppPrintPanel's side that talks to CUPS, through `nightdrive printers` (config/printers/cli.py, docs/printing.md), the
// same command Settings, the top bar and Claude use: which printers are here now (list --json: only those on this
// network, the default for it marked) and the files sent one after another (print FILE … --json). Whether LibreOffice
// is there decides if Office documents may go (the command turns them into PDFs with it). What it has to say (sending,
// sent, failed) comes out as said(), for the app's toast.
QtObject {
    id: root
    signal said(string text, bool danger)
    // The repo's own command, not ~/.local/bin's (every app is plugins/<id>/app): a worktree's app then runs its own printers' code
    readonly property string nightdrive: Quickshell.shellDir + "/../../../bin/nightdrive"

    property var printers: []             // list --json's rows
    property bool loading: false
    property string error: ""             // CUPS missing or not answering: its words
    property bool hasOffice: false
    readonly property bool sending: queue.length > 0 || printer.running

    function label(p) { return p.dnssd_name || p.info || p.name }
    function base(p) { return p.slice(p.lastIndexOf("/") + 1) }
    // A path as `nightdrive printers --wire` reads it (Files' Format.wire): "%" as "%25", and a byte that isn't UTF-8
    // (Python's surrogateescape, U+DC80–U+DCFF, which Qt drops from argv) as "%XX" (#4895)
    function wire(s) {
        return String(s).replace(/%|[\uD800-\uDBFF][\uDC00-\uDFFF]|[\uDC80-\uDCFF]/g, m =>
            m === "%" ? "%25" : m.length === 1 && m.charCodeAt(0) >= 0xDC80 ? "%" + (m.charCodeAt(0) - 0xDC00).toString(16).toUpperCase() : m)
    }

    function refresh() {
        loading = true
        error = ""
        lister.running = false
        lister.running = true
        office.running = false
        office.running = true
    }

    readonly property Process lister: Process {
        command: [root.nightdrive, "printers", "list", "--json"]
        stdout: StdioCollector { id: listOut }
        stderr: StdioCollector { id: listErr }
        // The printers before loading's end: PrintPanel reads an empty list then as none here
        onExited: code => {
            let d = null
            try { d = JSON.parse(listOut.text) } catch (e) {}
            if (code === 0 && Array.isArray(d)) root.printers = d
            else {
                root.printers = []
                root.error = (d && d.error) || listErr.text.trim() || "The printers couldn't be read"
            }
            root.loading = false
        }
    }
    readonly property Process office: Process {
        command: ["bash", "-c", "command -v soffice || command -v libreoffice"]
        onExited: code => root.hasOffice = code === 0
    }

    // Each file on its own `print`, in order: one that fails says so and the rest still go
    property var queue: []                // [{ path, args }]
    property int sent: 0
    property var failed: []
    property string to: ""                // the printer's name for the words

    function send(paths, opts) {
        const args = ["--printer", opts.printer, "--copies", String(opts.copies), "--duplex", opts.duplex ? "long" : "off"]
        if (opts.pages) args.push("--pages", opts.pages)
        to = opts.label
        sent = 0
        failed = []
        queue = paths.map(p => ({ path: p, args: args }))
        said(paths.length === 1 ? "Printing “" + base(paths[0]) + "” on " + to + "…"
                                   : "Printing " + paths.length + " files on " + to + "…", false)
        next()
    }
    function next() {
        if (!queue.length) { done(); return }
        const job = queue[0]
        queue = queue.slice(1)
        printer.file = job.path
        // --wire, every argument so: a Latin-1 name keeps the byte Qt drops from argv (#4895)
        printer.command = [nightdrive, "printers", "--wire", "print", wire(job.path)].concat(job.args.map(wire)).concat(["--json"])
        printer.running = true
    }
    function done() {
        if (!failed.length) {
            said(sent === 1 ? "Sent to " + to + ": the printer tells when it's done" : "Sent " + sent + " files to " + to, false)
            return
        }
        const f = failed[0]
        said(failed.length === 1 ? f.why : failed.length + " files weren't printed: " + f.why, true)
    }
    readonly property Process printer: Process {
        property string file: ""
        stdout: StdioCollector { id: printOut }
        stderr: StdioCollector { id: printErr }
        onExited: code => {
            let d = null
            try { d = JSON.parse(printOut.text) } catch (e) {}
            if (code === 0 && d && d.job !== undefined) root.sent++
            else root.failed = root.failed.concat([{ file: file, why: (d && d.error) || printErr.text.trim() || "“" + root.base(file) + "” couldn't be printed" }])
            root.next()
        }
    }
}
