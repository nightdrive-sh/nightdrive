import QtQuick
import Quickshell.Io
import "Format.js" as Format
import "Pace.js" as Pace

// One change under way: lib/cli.py's command in a process of its own (Ops.run). One with a label ("Copying") that takes
// longer than a moment is shown (OpRow in the sidebar, OpLine in a narrow window, OpCard on a click): what these read is
// title, status, value, busy, details and note, the same of an upload (OpUpload), and stop() ends it: SIGTERM, on which
// cli.py removes the file it was writing and keeps what it had done, Undo included. Its text has no file's name in it but
// in details, so nothing moves as the files go by (#6170).
Process {
    id: p
    required property var ops
    property var then: null
    property var args: []
    property bool began: false
    property var last: null
    property string label: ""
    property var onProgress: null         // (d) for each progress line, as well: a card's own bar (#5169)
    // Of what: { to, from } folders (from "" when they are many), or { what: a name, at: the folder it is made in }; count: the progress counts these
    // ("pictures"), not bytes
    property var about: ({})

    readonly property int showAfter: 2000 // ms: shorter ones show nothing but their end
    property bool told: false
    property real done: 0
    property real total: 0                // 0: not known yet (the files are being counted)
    property string file: ""
    property var pace: Pace.start()
    property bool stopping: false

    readonly property bool stoppable: !stopping
    readonly property bool busy: total <= 0
    readonly property real value: total > 0 ? done / total : 0
    readonly property string title: label + (about.to ? " to " + ops.placeName(about.to) : about.what ? " " + about.what : "")
    readonly property string status: {
        if (stopping) return "Stopping…"
        if (busy) return "Getting ready…"
        const left = Pace.words(pace.minutes)
        return Math.min(100, Math.floor(100 * value)) + " %" + (left ? " · " + left : "")
    }
    readonly property var details: {
        const out = [["File", file]]
        if (!busy) out.push(["Done", about.count ? done + " of " + total + " " + about.count : Format.size(done) + " of " + Format.size(total)])
        if (!about.count) out.push(["Speed", Pace.rateOf(pace) > 0 ? Format.size(Pace.rateOf(pace)) + "/s" : ""])
        if (about.from) out.push(["From", ops.app.tilde(about.from)])
        if (about.to) out.push(["To", ops.app.tilde(about.to)])
        return out
    }
    readonly property string note: ""
    function stop() { if (running && !stopping) { stopping = true; signal(15) } }

    // The clock goes on without a progress line too: a network drive that stands still is slower, not steady
    readonly property Timer clock: Timer {
        interval: 1000; repeat: true
        running: p.told && !p.busy
        onTriggered: p.pace = Pace.look(p.pace, Date.now() / 1000, p.done, p.total)
    }
    readonly property Timer wait: Timer { interval: p.showAfter; running: p.running && p.label !== ""; onTriggered: { p.told = true; p.ops.show(p) } }

    function end(result, why) {
        const f = then
        ops.gone(p)
        f(result, why)
        destroy()
    }
    stdout: SplitParser {
        onRead: line => {
            let d
            try { d = JSON.parse(line) } catch (e) { return }
            if (d.progress === undefined) { p.last = d; return }
            if (p.onProgress) p.onProgress(d)
            if (d.label) p.label = d.label      // a drop: moved or copied, which cli.py finds out
            p.done = d.progress; p.file = d.name
            p.total = d.total > 1 || p.about.count ? d.total : 0      // versions.py's first line is 0 of 1: still finding it
        }
    }
    stderr: StdioCollector { id: err }
    stdinEnabled: true
    // NUL between the arguments and none after the last, so an empty last one (place-move's --before) stays;
    // a name that isn't UTF-8 keeps its bytes (Format.wire); closing stdin waits for what is written to go
    onStarted: { began = true; write(args.map(Format.wire).join("\0")); args = []; stdinEnabled = false }
    onExited: code => end(code === 0 ? last : null, err.text.trim().split("\n").pop() || "That didn't work: files log says why.")
    // Never started: running goes false with no started before it, and no exited after
    onRunningChanged: if (!running && !began) end(null, "That didn't work: Files couldn't start its helper.")
}
