import QtQuick
import Quickshell

// A change under way that this window didn't begin (#6172): another window did, or one that is gone (closed, or Files loaded
// again). It is known by the record it keeps of itself (lib/jobs.py), and stopped through it.
OpJob {
    required property string key          // the record's id
    told: true
    function stop() {
        if (stopping) return
        stopping = true
        Quickshell.execDetached(["python3", ops.app.helper, "job-stop", key])
    }
}
