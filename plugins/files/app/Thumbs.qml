import QtQuick
import Quickshell
import Quickshell.Io
import "Format.js" as Format

// The grid's thumbnails: lib/thumbs.py finds or draws them in the freedesktop cache (~/.cache/thumbnails, shared with
// Nautilus and the others) and prints each as it is ready; got maps a file's path to its thumbnail's URL. Asked for the
// rows on show whenever they change (a moment later, so a folder read in parts or j held down asks once), only for
// the files not asked yet as they are now (path and modified time): a picture changed is drawn again, and one that
// can't be drawn isn't tried at every change (#5785). A new folder stops the last one's run; a change in the same one
// doesn't, or a video would never be drawn beside a file written on and on. Pictures, PDFs, videos, 3D models (3MF,
// STL) and G-code only (Format.isDrawn).
Item {
    id: root
    required property string helperDir   // plugins/files/lib
    property var rows: []                // { path, dir, modified }
    property bool on: false              // the grid is on show: nothing is drawn for the list
    property string size: "large"         // thumbs.py's: large (256 px) or x-large (512)
    property var got: ({})                // path → thumbnail URL, for size
    property var pending: ({})
    property var asked: ({})              // path → the file's time when it was answered, with a thumbnail or without
    property var next: ({})               // path → time: the run about to start
    property var batch: ({})              // the same of the run going on
    property bool again: false            // the rows changed during a run let go on: asked for the rest after it

    onRowsChanged: if (on) later.restart()
    onOnChanged: if (on) later.restart()
    // batch too: a line still coming from the run stopped is of the old size
    onSizeChanged: { runner.running = false; got = ({}); pending = ({}); asked = ({}); batch = ({}); if (on) later.restart() }

    // As text: an invalid date (a broken link's) is NaN, which never equals itself and would be asked again for ever
    function time(r) { return String(r.modified ? r.modified.valueOf() : "") }

    Timer { id: later; interval: 150; onTriggered: root.ask() }
    function ask() {
        const want = rows.filter(r => !r.dir && Format.isDrawn(r.path.slice(r.path.lastIndexOf("/") + 1)) && asked[r.path] !== time(r))
        again = false
        if (runner.running) {
            // Still at work on what is on show (one of them changed is asked again after)
            const shown = {}
            for (const r of rows) shown[r.path] = true
            const left = Object.keys(batch).filter(p => asked[p] !== batch[p])
            if (left.length && left.every(p => shown[p])) { again = true; return }
            runner.running = false
        }
        if (!want.length) return
        next = {}
        for (const r of want) next[r.path] = time(r)
        runner.stdinEnabled = true       // closed by the run before
        runner.running = true
    }

    // Lines come fast from the cache: the map changes a few times a second, not once per file, as each change redraws
    // every tile that reads it
    Timer { id: flush; interval: 100; onTriggered: root.apply() }
    function apply() {
        const g = Object.assign({}, got)
        for (const p in pending) { if (pending[p]) g[p] = pending[p]; else delete g[p] }
        pending = ({})
        got = g
    }
    Process {
        id: runner
        command: ["python3", root.helperDir + "/thumbs.py", root.size, "--paths-from", "-"]
        stdinEnabled: true
        // On stdin: a very large folder's paths would pass argv's limit
        onStarted: { root.batch = root.next; write(Object.keys(root.batch).map(Format.wire).join("\0")); stdinEnabled = false }
        stdout: SplitParser {
            onRead: line => {
                let d
                try { d = JSON.parse(line) } catch (e) { return }
                const time = root.batch[d.path]
                if (time === undefined) return
                root.asked[d.path] = time
                // The file's time in the URL: a thumbnail drawn again for a changed file keeps its name, and Qt's
                // cache would show the old one
                root.pending[d.path] = Format.url(d.thumb) + "?" + encodeURIComponent(time)
                if (!flush.running) flush.start()
            }
        }
        // Run through (not stopped for newer rows): those it said nothing of can't be drawn as they are now, and a
        // picture that was before its change loses its old thumbnail
        onExited: (code, status) => {
            if (code === 0 && status === 0)
                for (const p in root.batch) if (root.asked[p] !== root.batch[p]) { root.asked[p] = root.batch[p]; root.pending[p] = "" }
            root.batch = {}
            root.apply()
            if (root.again) { root.again = false; later.restart() }
        }
    }
}
