import QtQuick
import Quickshell.Io

// `photos cloud …` (or icloud, by area) for the window, one after another: a job is { args, then(got), input, told(line) }. got is the command's
// answer, with error { kind, text } when it couldn't be done; input goes to its stdin; told gets the lines of a fetch under way
Item {
    id: root
    required property string command
    property string area: "cloud"
    property var jobs: []                   // the first is under way
    signal did()
    function add(job) { jobs = jobs.concat([job]); if (jobs.length === 1) next() }
    function next() { if (jobs.length) one.createObject(root, { job: jobs[0] }) }
    Component {
        id: one
        Process {
            id: process
            property var job
            property bool began: false
            property var got: null
            running: true
            command: [root.command, root.area, job.args[0], "--json"].concat(job.args.slice(1))
            stdinEnabled: true
            // A line for each second of a fetch, and the answer last
            stdout: SplitParser {
                onRead: line => {
                    let d
                    try { d = JSON.parse(line) } catch (e) { return }
                    if (d.got !== undefined && process.job.told) process.job.told(d); else process.got = d
                }
            }
            stderr: StdioCollector { id: why }
            onStarted: { began = true; if (job.input) write(job.input); stdinEnabled = false }
            onExited: finish(got || { error: { kind: "failed", text: why.text.trim().split("\n").pop().replace(/^photos: /, "") || "Photos’ command failed." } })
            onRunningChanged: if (!running && !began) finish({ error: { kind: "failed", text: "Photos’ command couldn’t start." } })
            function finish(got) {
                root.jobs = root.jobs.slice(1)
                root.next()                     // before then(), which may add one that begins at once
                process.job.then(got)
                root.did()
                destroy()
            }
        }
    }
}
