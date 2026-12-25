import QtQuick
import Quickshell.Io

// One question at a time to a command that answers JSON, where only the newest counts: ask(args, then) stops the one under
// way, whose then() is never called (a search as one types; kit's AppCli asks each in its turn). then(data, error).
Item {
    id: root
    property var command: []
    property var environment: ({})      // over the window's own; null takes one away
    property var job: null
    property var next: null
    readonly property bool busy: job !== null || next !== null

    function ask(args, then) {
        next = { args: args, then: then }
        job = null
        if (proc.running) proc.running = false; else go()
    }
    function drop() { next = null; job = null; proc.running = false }
    function go() {
        job = next
        next = null
        proc.command = command.concat(job.args)
        proc.running = true
    }
    Process {
        id: proc
        environment: root.environment
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            const done = root.job
            root.job = null
            if (root.next) { root.go(); return }
            if (!done) return
            let data = null
            if (code === 0) try { data = JSON.parse(out.text) } catch (e) {}
            done.then(data, code === 0 ? "" : err.text.trim().split("\n").pop() || "Something went wrong.")
        }
    }
}
