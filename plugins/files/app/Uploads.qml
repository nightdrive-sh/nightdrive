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
    readonly property var rows: all.filter(u => u.shown && !jobs.some(j => j.about.to && within(j.about.to, u.path)))
    property bool on: false
    readonly property Component maker: Component { OpUpload {} }

    function within(p, dir) { return p === dir || p.startsWith(dir + "/") }
    function watch() { if (!on) { on = true; reader.running = true } }
    // After a change into a folder: only a network drive's has uploads
    function changedIn(folder) {
        if (app.places.data.devices.some(d => d.path && (d.device || "").startsWith("netdrive:") && within(folder, d.path))) watch()
    }
    readonly property bool told: app.places.data.devices.some(d => d.uploads > 0)
    onToldChanged: if (told) watch()

    function took(drives) {
        let next = []
        for (const d of drives) {
            const u = all.find(x => x.path === d.path) || (d.left > 0 ? maker.createObject(root, { drive: d.name, path: d.path }) : null)
            if (!u) continue
            u.left = d.left; u.failed = d.failed
            if (d.left > 0) {
                u.peak = Math.max(u.peak, d.left)
                u.looks++
                if (u.looks >= looksToShow) u.shown = true
                next.push(u)
            } else if (u.shown) {
                if (d.failed) app.say(d.failed + (d.failed === 1 ? " file" : " files") + " couldn't be uploaded to " + d.name, true)
                else app.say("All uploaded to " + d.name)
            }
        }
        const gone = all.filter(u => next.indexOf(u) < 0)     // done, or its drive was unmounted
        all = next
        gone.forEach(u => u.destroy())
        on = next.length > 0
    }
    Process {
        id: reader
        command: ["python3", root.app.helper, "uploads"]
        property var got: null
        onStarted: got = null
        stdout: StdioCollector { onStreamFinished: { try { reader.got = JSON.parse(text).drives } catch (e) {} } }
        onExited: root.took(got || [])
    }
    Timer { interval: root.every; repeat: true; running: root.on; onTriggered: if (!reader.running) reader.running = true }
}
