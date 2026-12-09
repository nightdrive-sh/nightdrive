import Quickshell.Io

// A command whose output is delivered as the signal result(text).
// If `script` is set, it is run with bash, stderr is merged into the output and exitCode is set.
// Pass secrets (e.g. a password) in the `environment` field, not on the command line.
Process {
    id: p
    property string script: ""
    property int exitCode: 0
    property bool stale: false
    signal result(string text)

    // Read again, also while a read runs: that one's answer may be from before a change, so it is dropped and the read
    // runs once more after it (#4755); running = true would do nothing then
    function reread() { if (running) stale = true; else running = true }
    onRunningChanged: if (!running && stale) { stale = false; running = true }

    command: script !== "" ? ["bash", "-c", "exec 2>&1\n" + script + "\necho \"__EXIT:$?\""] : []

    stdout: StdioCollector {
        onStreamFinished: {
            if (p.stale) return   // a stale answer: a fresh read follows
            let t = text
            if (p.script !== "") {
                const m = t.match(/__EXIT:(\d+)\s*$/)
                p.exitCode = m ? parseInt(m[1]) : -1
                t = t.replace(/__EXIT:\d+\s*$/, "")
            }
            p.result(t)
        }
    }
}
