import QtQuick
import Quickshell
import qs
import "Lasting.js" as Lasting

// Changes written by programs, one at a time and in order (ShQueue), that all get written: the one that runs goes on as
// the window closes (Lasting.js), and those left waiting then go on by themselves after it. Each reads a whole file and
// writes it back, so they share a lock, named for what they write.
//   Writes { id: w; name: "dictation"; onWritten: (job, text, code) => … }     w.write([bin, "set", x], job)
ShQueue {
    id: q
    required property string name
    signal written(var job, string text, int code)
    readonly property string lock: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/nightdrive-" + name + "-prefs.lock"
    // -o: a program the command leaves running (EasyEffects) would hold the lock as long as it runs
    function write(argv, job) { run(Lasting.command(["flock", "-o", lock].concat(argv)), { argv: argv, job: job }) }
    onDone: (j, text, code) => written(j.job, text, code)
    Component.onDestruction: {
        const left = queue.map(j => j.job.argv)
        if (left.length) Quickshell.execDetached(["flock", "-o", lock, "bash", "-c",
            'while (($#)); do n=$1; shift; "${@:1:n}"; shift "$n"; done', "_"]
            .concat(...left.map(a => [String(a.length)].concat(a))))
    }
}
