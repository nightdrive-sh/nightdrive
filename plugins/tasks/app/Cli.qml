import QtQuick
import Quickshell
import Quickshell.Io

// lib/cli.py's commands one after another: run(args, then, input). then(data, error, text) gets the --json output parsed,
// or the command's own words when it failed (cli.py writes them for a reader, its last line), and the output as it
// came, for a poll to see it is the same as last time (#3957). input goes to stdin (a note: edit --note-file -).
Item {
    id: cli
    // Another command of the same kind may be given (InboxDraft: the core's inbox/cli.py)
    property string helper: Quickshell.shellDir + "/../lib/cli.py"
    property var queue: []
    property var job: null

    function run(args, then, input) {
        queue = queue.concat([{ args: args, then: then || (() => {}), input: input === undefined ? null : input }])
        next()
    }
    function next() {
        if (job || queue.length === 0) return
        job = queue[0]
        queue = queue.slice(1)
        proc.command = ["python3", helper].concat(job.args)
        proc.stdinEnabled = job.input !== null
        proc.running = true
    }

    Process {
        id: proc
        // The window's changes are the user's (signal_emit.by), even when it was started from a Claude session's
        // shell and has its CLAUDECODE (#3889)
        environment: ({ NIGHTDRIVE_TASKS_BY: "user" })
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onStarted: if (cli.job && cli.job.input !== null) { write(cli.job.input); stdinEnabled = false }
        onExited: code => {
            const done = cli.job
            cli.job = null
            let d = null
            if (code === 0) try { d = JSON.parse(out.text) } catch (e) {}
            done.then(d, code === 0 ? "" : (err.text.trim().split("\n").pop() || "That didn't work: tasks log says why."), out.text)
            cli.next()
        }
    }
}
