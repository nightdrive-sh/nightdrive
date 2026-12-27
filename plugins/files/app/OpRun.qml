import QtQuick
import Quickshell.Io
import "Format.js" as Format

// One change this window began: lib/cli.py's command in a process of its own (Ops.run). One with a label ("Copying") that
// takes longer than a moment is shown (OpJob), and stop() ends it: SIGTERM, on which cli.py removes the file it was
// writing and keeps what it had done, Undo included.
OpJob {
    id: job
    required property var command
    property var then: null
    property var args: []
    property var onProgress: null         // (d) for each progress line, as well: a card's own bar (#5169)
    property bool began: false
    property var last: null

    readonly property int showAfter: 2000 // ms: shorter ones show nothing but their end
    function start() { proc.running = true }
    function stop() { if (proc.running && !stopping) { stopping = true; proc.signal(15) } }

    readonly property Timer wait: Timer { interval: job.showAfter; running: job.proc.running && job.label !== ""; onTriggered: { job.told = true; job.ops.show(job) } }

    function end(result, why) {
        const f = then
        ops.gone(job)
        f(result, why)
        destroy()
    }
    readonly property Process proc: Process {
        id: p
        command: job.command
        stdout: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                if (d.progress === undefined) { job.last = d; return }
                if (job.onProgress) job.onProgress(d)
                job.at({ done: d.progress, total: d.total, name: d.name, label: d.label })
            }
        }
        stderr: StdioCollector { id: err }
        stdinEnabled: true
        // NUL between the arguments and none after the last, so an empty last one (place-move's --before) stays;
        // a name that isn't UTF-8 keeps its bytes (Format.wire); closing stdin waits for what is written to go
        onStarted: { job.began = true; if (job.label) job.ops.own(p.processId); write(job.args.map(Format.wire).join("\0")); job.args = []; stdinEnabled = false }
        onExited: code => job.end(code === 0 ? job.last : null, err.text.trim().split("\n").pop() || "That didn't work: files log says why.")
        // Never started: running goes false with no started before it, and no exited after
        onRunningChanged: if (!running && !job.began) job.end(null, "That didn't work: Files couldn't start its helper.")
    }
}
