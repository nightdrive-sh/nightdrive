import QtQuick
import Quickshell.Io

// One command at a time with its stdin, its answer to a callback: run(argv, stdin, done(code, stdout, stderr)). The
// window's reads, saves and pickers go through it, each a Run of its own so one never waits for another. A run asked
// for while one runs waits its turn: written over the running one, neither's answer came and it stayed busy for good
// (#4771).
Item {
    id: root
    readonly property bool busy: job !== null || jobs.length > 0
    property var job: null                      // the one running: {argv, input, then}
    property var jobs: []                       // those waiting, the oldest first

    function run(argv, stdin, then) {
        jobs = jobs.concat([{ argv: argv, input: stdin === undefined ? null : stdin, then: then || null }])
        next()
    }
    function next() {
        if (job || proc.running || !jobs.length) return
        job = jobs[0]
        jobs = jobs.slice(1)
        proc.command = job.argv
        proc.stdinEnabled = job.input !== null
        proc.running = true
    }
    function finish(code, stdout, stderr) {
        const then = job ? job.then : null
        job = null
        if (then) then(code, stdout, stderr)
    }

    Process {
        id: proc
        onStarted: if (stdinEnabled) { write(root.job.input); stdinEnabled = false }   // the end of stdin ends the read
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => root.finish(code, out.text, err.text.trim().split("\n").pop() || "")
        // After exited; with the job still there the command never started, which has no exited
        onRunningChanged: {
            if (running) return
            if (root.job) root.finish(-1, "", "Couldn't run " + root.job.argv[0])
            root.next()
        }
    }
}
