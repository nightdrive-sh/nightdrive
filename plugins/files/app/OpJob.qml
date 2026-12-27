import QtQuick
import "Format.js" as Format
import "Pace.js" as Pace

// A change under way as its row shows it (OpRow in the sidebar, OpLine in a narrow window, OpCard on a click): what these
// read is title, status, value, busy, details and note, the same of an upload (OpUpload), and stop(). OpRun is one this
// window began, OpKept one it knows by its record. Its text has no file's name in it but in details, so nothing moves as
// the files go by (#6170).
QtObject {
    id: job
    required property var ops
    property string label: ""
    // Of what: { to, from } folders (from "" when they are many), or { what: a name, at: the folder it is made in }; count: the progress counts these
    // ("pictures"), not bytes
    property var about: ({})
    property bool told: false             // on show
    property real done: 0
    property real total: 0                // 0: not known yet (the files are being counted)
    property string file: ""
    property var pace: Pace.start()
    property bool stopping: false

    readonly property bool stoppable: !stopping
    readonly property bool busy: total <= 0
    readonly property real value: total > 0 ? done / total : 0
    readonly property string title: label + (about.to ? " to " + ops.placeName(about.to) : about.what ? " " + about.what : "")
    readonly property string status: {
        if (stopping) return "Stopping…"
        if (busy) return "Getting ready…"
        const left = Pace.words(pace.minutes)
        return Math.min(100, Math.floor(100 * value)) + " %" + (left ? " · " + left : "")
    }
    readonly property var details: {
        const out = [["File", file]]
        if (!busy) out.push(["Done", about.count ? done + " of " + total + " " + about.count : Format.size(done) + " of " + Format.size(total)])
        if (!about.count) out.push(["Speed", Pace.rateOf(pace) > 0 ? Format.size(Pace.rateOf(pace)) + "/s" : ""])
        if (about.from) out.push(["From", ops.app.tilde(about.from)])
        if (about.to) out.push(["To", ops.app.tilde(about.to)])
        return out
    }
    readonly property string note: ""

    // How far it is, as cli.py tells it: a drop's label comes with it, moved or copied, which cli.py finds out
    function at(d) {
        if (d.label) label = d.label
        done = d.done; file = d.name
        total = d.total > 1 || about.count ? d.total : 0      // versions.py's first line is 0 of 1: still finding it
    }
    // The clock goes on without a progress line too: a network drive that stands still is slower, not steady
    readonly property Timer clock: Timer {
        interval: 1000; repeat: true
        running: job.told && !job.busy
        onTriggered: job.pace = Pace.look(job.pace, Date.now() / 1000, job.done, job.total)
    }
}
