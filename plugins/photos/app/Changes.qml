import QtQuick
import Quickshell.Io
import "kit/FilePath.js" as FilePath

// The commands that change the library (`photos trash`, `move` …), one after another in the order they were asked for.
// The paths go on their stdin: thousands don't fit in a command's arguments. Each is told of when it has ended:
// then({ done: [[was, now], …], failed: [{ file, why }, …] }), or { error } when nothing of it could be done
Item {
    id: root
    required property var store
    property var queue: []
    readonly property bool busy: queue.length > 0
    Binding { target: root.store; property: "held"; value: root.busy }

    function run(args, files, then) {
        queue = queue.concat([{ args: args, files: files, then: then }])
        if (queue.length === 1) next()
    }
    function next() { if (queue.length) one.createObject(root, { job: queue[0] }) }
    function ended(job, got) {
        // First: the photos come anew as the last job leaves the queue (held), and their new places are then known
        job.then(got)
        store.late = true
        queue = queue.slice(1)
        next()
    }

    Component {
        id: one
        Process {
            id: process
            property var job
            property bool began: false
            running: true
            // What the job says comes last: it may end in -- and a folder whose name starts with a -
            command: [root.store.command, job.args[0], "--json", "--cached"].concat(job.files ? ["--stdin"] : [], job.args.slice(1))
            stdinEnabled: true
            stdout: StdioCollector { id: said }
            stderr: StdioCollector { id: complaint }
            onStarted: { began = true; if (job.files) write(job.files.map(FilePath.wire).join("\0")); stdinEnabled = false }
            onExited: code => {
                let got = null
                if (code === 0) try { got = JSON.parse(said.text) } catch (e) {}
                finish(got || { error: complaint.text.trim().split("\n").pop().replace(/^photos: /, "") || "Photos’ command failed." })
            }
            // Never started: no exit comes either
            onRunningChanged: if (!running && !began) finish({ error: "Photos’ command couldn’t start." })
            function finish(got) { root.ended(job, got); destroy() }
        }
    }
}
