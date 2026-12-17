import QtQuick
import Quickshell.Io
import "Format.js" as Format

// A PDF's pages in the big preview (QuickLookBody, #5358): ← → turn them. peek gives the first page and the count;
// another page is drawn by `cli.py pdf-page` only when turned to and kept in the cache, so a 500-page PDF costs no more
// than its first page until you turn. The page shown stays until the next one is drawn, so a turn doesn't flash empty,
// and a key held down asks only for the page it stops at: a draw still running is stopped for the next.
Item {
    id: root
    required property var info
    required property string helper
    readonly property int pages: info && info.pages ? info.pages : 0
    // The file on disk: an archive's member or a backup's version is a copy (`file`), else the path itself
    readonly property string file: info ? (info.file || info.path) : ""
    property int page: 1
    property string picture: ""       // the turned-to page's PNG; "" on page 1, which is peek's picture
    property bool failed: false       // the page couldn't be drawn
    readonly property bool drawing: drawer.running

    onFileChanged: { page = 1; picture = ""; failed = false; next = null; if (drawer.running) drawer.running = false }

    // d pages on (−1 back); false when there is no page there, so the key can go elsewhere
    function turn(d) {
        const n = Math.max(1, Math.min(pages, page + d))
        if (n === page || pages < 2) return false
        page = n
        failed = false
        if (n === 1) { picture = ""; next = null; if (drawer.running) drawer.running = false; return true }
        next = ["python3", helper, "--wire", "pdf-page", Format.wire(file), String(n)]
        if (drawer.running) drawer.running = false   // the next one starts once it is gone
        else start()
        return true
    }
    property var next: null
    function start() { drawer.command = next; next = null; drawer.running = true }
    Process {
        id: drawer
        onRunningChanged: if (!running && root.next) root.start()
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const d = JSON.parse(text)
                    if (d.path !== root.file || d.page !== root.page) return    // an older turn's
                    root.picture = d.picture || ""
                    root.failed = !d.picture
                } catch (e) {}
            }
        }
    }
}
