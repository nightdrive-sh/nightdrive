import QtQuick
import Quickshell
import Quickshell.Io
import qs.kit
import "Format.js" as Format
import "Versions.js" as Words

// What Previous versions shows (VersionsPanel), read from the backup: the versions of one path, a line as each is found
// (the repository may be far away, so the first shows while the rest are looked for), and a folder's contents in one of
// them, and in the folders under it. lib/versions.py runs `nightdrive backup`; stop() ends a look at once.
QtObject {
    id: root
    required property var app             // FilesWindow: helper
    property string path: ""              // whose versions
    property var found: []                // its versions, newest first
    property var end: null                // the last line: every backup looked at
    property int looked: 0
    property int of: 0
    property var levels: []               // the folders gone into: [{ snapshot, time, path, entries, at }]
    readonly property var level: levels.length ? levels[levels.length - 1] : null
    property bool loading: false
    property bool slow: false             // nothing for a while: said, so it doesn't look stuck
    property string error: ""
    property int current: 0

    // Rows as the list and the big preview take them. path names the version, as peek answers with it; at is where it is
    readonly property var rows: level ? (level.entries || []).map(e => ({
            path: level.snapshot + ":" + e.path, at: e.path, name: e.name, dir: e.kind === "dir", link: e.kind === "link", size: e.size,
            snapshot: level.snapshot, time: level.time, here: e.here, current: false, member: "", opens: "⏎ restores it", waits: waiting }))
        : found.map(v => ({
            path: v.snapshot + ":" + path, at: path + (linked ? "/" : ""), linked: linked, name: Format.base(path), dir: v.kind === "dir", link: v.kind === "link", size: v.size,
            items: v.items, snapshot: v.snapshot, time: v.time, here: true, current: v.current, member: "", opens: "⏎ restores it", waits: waiting }))
    readonly property string waiting: "Getting it from the backup…"
    // The folder on show rather than a row: when its path is a link, the folder it leads to is meant, not the link, and
    // a version of it can only go beside: in the link's place it would leave the present folder where it is
    property bool inside: false
    property bool linked: false
    readonly property var picked: rows[current] || null

    function open(p, folder) {
        stop()
        path = p; inside = folder; linked = false; found = []; end = null; levels = []; looked = 0; of = 0; current = 0
        read(["version-list", Format.wire(p) + (folder && p !== "/" ? "/" : "")])
    }
    function again() { level ? enter(levels.length - 1) : open(path, inside) }
    function into(row) {
        if (!row || !row.dir) return
        stop()
        levels = levels.concat([{ snapshot: row.snapshot, time: row.time, path: row.at.replace(/(.)\/$/, "$1"), entries: null, from: current }])
        enter(levels.length - 1)
    }
    function enter(i) { current = 0; read(["version-contents", levels[i].snapshot, Format.wire(levels[i].path)]) }
    // Back to the folder above, or the versions, where one was; a list of versions cut short goes on from the start
    function out() {
        if (!level) return false
        const was = level.from
        stop()
        error = ""
        levels = levels.slice(0, -1)
        current = was
        if (!level && !end) open(path, inside)
        return true
    }
    function stop() { next = null; loading = false; wait.stop(); slow = false; if (reader.running) reader.running = false }

    property var next: null
    function read(args) {
        error = ""; loading = true; slow = false
        wait.restart()
        next = ["python3", app.helper, "--wire"].concat(args)
        if (reader.running) reader.running = false       // the next starts once it has gone (onRunningChanged)
        else start()
    }
    function start() { reader.command = next; next = null; reader.wanted = true; reader.running = true }
    function took(d) {
        wait.restart(); slow = false
        if (d.version) found = found.concat([d.version])
        else if (d.looked !== undefined) { looked = d.looked; of = d.of; if (d.linked) linked = true }
        else if (d.done) end = d
        else if (d.entries && level) {
            // Those that aren't here now first: they are what one looks for
            const es = d.entries.map(e => Object.assign({ dir: e.kind === "dir" }, e))
            const all = Format.order(es.filter(e => !e.here), "name", false).concat(Format.order(es.filter(e => e.here), "name", false))
            levels = levels.slice(0, -1).concat([Object.assign({}, level, { entries: all })])
        }
    }
    readonly property Timer wait: Timer { interval: 12000; onTriggered: root.slow = true }
    readonly property Process reader: Process {
        id: reader
        property bool wanted: false
        // A line of one already stopped is nobody's: next is set, or loading is off
        stdout: SplitParser { onRead: line => { if (root.next || !root.loading) return; let d; try { d = JSON.parse(line) } catch (e) { return } root.took(d) } }
        stderr: StdioCollector { id: err }
        onExited: code => {
            if (root.next || !root.loading) return
            root.loading = false; root.wait.stop(); root.slow = false
            if (code !== 0) root.error = err.text.trim().split("\n").pop() || "The backup couldn't be read."
        }
        onRunningChanged: if (!running && root.next) root.start()
    }

    // backup.conf is there once `nightdrive backup setup` has run: without it the menu has no row
    readonly property bool configured: conf.loaded
    readonly property FileView conf: FileView {
        path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/nightdrive/backup.conf"
        watchChanges: true
        printErrors: false                // not set up is the usual case
        onFileChanged: reload()
    }
}
