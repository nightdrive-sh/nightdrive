import QtQuick
import Quickshell
import Quickshell.Io

// An app's command, one call after another (Tasks' lib/cli.py, Story's story.py): run(args, then, input) runs
// command + args; then(data, error, text) gets the --json output parsed, or the command's own words when it failed (its
// last line on stderr, written for a reader), and the output as it came, for a poll to see it is the same as last time
// (#3957). input goes to stdin (a note: edit --note-file -).
Item {
    id: cli
    property var command: []            // what args go after: ["python3", "/…/lib/cli.py"]
    property var environment: ({})      // more for the command's environment
    property string failure: "That didn't work."   // when a failed command said nothing
    property var queue: []
    property var job: null
    signal answered()                   // after each command's then(): Tasks' ⌘Z waits for those given before it (#5061)
    readonly property bool busy: job !== null || queue.length > 0      // destroyed while busy, its command is killed and then() never called (#4642)

    function run(args, then, input) {
        queue = queue.concat([{ args: args, then: then || (() => {}), input: input === undefined ? null : input }])
        next()
    }
    function next() {
        if (job || queue.length === 0) return
        job = queue[0]
        queue = queue.slice(1)
        proc.command = cli.command.concat(job.args)
        proc.stdinEnabled = job.input !== null
        proc.running = true
    }

    Process {
        id: proc
        environment: cli.environment
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onStarted: if (cli.job && cli.job.input !== null) { write(cli.job.input); stdinEnabled = false }
        onExited: code => {
            const done = cli.job
            cli.job = null
            let d = null
            if (code === 0) try { d = JSON.parse(out.text) } catch (e) {}
            // An error in one caller's then() leaves the rest of the queue running (#4642)
            try { done.then(d, code === 0 ? "" : (err.text.trim().split("\n").pop() || cli.failure), out.text) }
            catch (e) { console.warn("AppCli: after " + done.args[0] + ": " + e + "\n" + e.stack) }
            cli.answered()
            cli.next()
        }
    }
}
