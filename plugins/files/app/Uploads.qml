import QtQuick
import Quickshell.Io

// What the network drives have still to upload (`cli.py uploads`, netdrives.py): a row for each drive after a copy into
// it (OpUpload), and "All uploaded" at the end, as only then is the copy where it was put. Asked only while there is
// something: after a change into such a drive, or when the sidebar's read of the drives (Places) told of some. A
// file or two saved there are up in seconds and show nothing: a row comes at the third look that finds some.
Item {
    id: root
    required property var app
    required property var jobs            // Ops': a drive being copied into shows that copy, its queue only after it
    readonly property int every: 4000
    readonly property int looksToShow: 3
    property var all: []                  // an OpUpload for each drive with some
    readonly property var rows: all.filter(u => u.shown && !copying(u.path))
    property bool on: false
    property int more: 0                  // looks still to take whatever they find: rclone may not have queued it yet
    readonly property int zeros: 2        // and how many must find none before that is said
    readonly property Component maker: Component { OpUpload {} }

    function within(p, dir) { return p === dir || p.startsWith(dir + "/") }
    function copying(drive) { return jobs.some(j => within(j.about.to || j.about.at || "", drive)) }
    function watch() { more = zeros; if (!on) { on = true; reader.running = true } }
    // After a change into a folder: only a network drive's has uploads
    function changedIn(folder) {
        if (app.places.data.devices.some(d => d.path && (d.device || "").startsWith("netdrive:") && within(folder, d.path))) watch()
    }
    // A copy into folder that wasn't whole (its error is said then): once the queue is empty, "All uploaded" would be
    // taken for that copy too (#6171)
    property var partly: []               // the drives with one
    function notWhole(folder) {
        const d = app.places.data.devices.find(d => d.path && (d.device || "").startsWith("netdrive:") && within(folder, d.path))
        if (d && partly.indexOf(d.path) < 0) partly = partly.concat([d.path])
    }
    readonly property bool told: app.places.data.devices.some(d => d.uploads > 0)
    onToldChanged: if (told) watch()

    // drives: null when Network Drives didn't answer, and a drive's left when its rclone didn't: not known is not none, so
    // what was there stays and is asked again
    function took(drives) {
        if (!drives) return
        let next = []
        more = Math.max(0, more - 1)
        for (const d of drives) {
            const u = all.find(x => x.path === d.path) || (d.left > 0 ? maker.createObject(root, { drive: d.name, path: d.path }) : null)
            if (!u) continue
            if (d.left === null) { next.push(u); continue }
            u.left = d.left; u.failed = d.failed
            if (d.left > 0) {
                u.peak = Math.max(u.peak, d.left)
                u.looks++; u.none = 0
                if (u.looks >= looksToShow) u.shown = true
                next.push(u)
            } else if (++u.none < zeros || copying(u.path)) next.push(u)      // a copy still going puts more there
            else if (u.shown) {
                if (d.failed) app.say(d.failed + (d.failed === 1 ? " file" : " files") + " couldn't be uploaded to " + d.name, true)
                else if (partly.indexOf(u.path) >= 0) app.say("Uploaded to " + d.name + ", but not everything was copied there", true)
                else app.say("All uploaded to " + d.name)
            }
        }
        const gone = all.filter(u => next.indexOf(u) < 0)     // done, or its drive was unmounted
        all = next
        gone.forEach(u => u.destroy())
        on = next.length > 0 || more > 0
        if (!on && partly.length) partly = []
    }
    Process {
        id: reader
        command: ["python3", root.app.helper, "uploads"]
        property var got: null
        onStarted: got = null
        stdout: StdioCollector { onStreamFinished: { try { reader.got = JSON.parse(text).drives } catch (e) {} } }
        onExited: root.took(got)
    }
    Timer { interval: root.every; repeat: true; running: root.on; onTriggered: if (!reader.running) reader.running = true }
}
