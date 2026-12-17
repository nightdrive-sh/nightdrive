import Quickshell.Io

// Commands run one at a time, in the order given (#4755). A Process whose command is set again while it runs starts
// the new one once the old ends, but a third set meanwhile replaces the second: three quick changes kept only the first
// and the last. Here each run() waits its turn instead.
//
//   ShQueue { id: q; onDone: (job, text, code) => … }
//   q.run([bin, "set", x], { what: x })          // job: anything, given back to done
//   q.run(["bash", "-c", script], null, { ID: id })   // environment for this one command
//
// stderr is merged into the text (a command's error is what the user should see; mergeStderr: false leaves it out, for
// JSON read from stdout), and code is its exit status.
Process {
    id: p
    property bool mergeStderr: true
    property var queue: []
    property var current: null          // the job running now: { command, env, job }
    property string out: ""
    property bool gotOut: false
    property bool exited: false
    readonly property bool busy: current !== null || queue.length > 0
    signal done(var job, string text, int exitCode)

    function run(cmd, job, env) {
        queue = queue.concat([{ command: cmd, env: env || ({}), job: job === undefined ? null : job }])
        if (current === null) next()
    }
    function next() {
        const j = queue[0]
        queue = queue.slice(1)
        current = j
        gotOut = false; exited = false; out = ""
        environment = j.env
        command = ["bash", "-c", (mergeStderr ? "exec 2>&1; " : "") + '"$@"; echo "__EXIT:$?"', "bash"].concat(j.command)
        running = true
    }
    // Both the output's end and the exit: the next may start only once this one has exited (before it, running = true
    // does nothing), and its text belongs to this job
    function finish() {
        if (!gotOut || !exited || current === null) return
        const j = current
        const m = out.match(/__EXIT:(\d+)\s*$/)
        const text = out.replace(/__EXIT:\d+\s*$/, "")
        current = null
        done(j.job, text, m ? parseInt(m[1]) : -1)
        if (current === null && queue.length) next()   // (done may have started one already)
    }

    onRunningChanged: if (!running && current !== null) { exited = true; finish() }
    stdout: StdioCollector {
        onStreamFinished: { p.out = text; p.gotOut = true; p.finish() }
    }
}
