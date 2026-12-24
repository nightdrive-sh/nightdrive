import QtQuick
import Quickshell
import Quickshell.Io

// The pages and their rows, read from lib/pages.py, as `settings --json` gives them: the sidebar, a page and the search
// all go by this list. Read again as the window comes forward, as a plugin may have come or gone meanwhile.
Item {
    id: root
    property var pages: []
    property string error: ""
    signal loaded()

    function page(id) { return pages.find(p => p.id === id) || null }
    // One asked for while it reads: once more after it, as that one may have read what has changed since
    property bool again: false
    function refresh() { if (reader.running) again = true; else reader.running = true }

    property string last: ""
    Process {
        id: reader
        running: true
        command: ["python3", "-I", Quickshell.shellDir + "/lib/pages.py", "--json"]
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            if (root.again) { root.again = false; Qt.callLater(root.refresh) }
            if (code !== 0) { root.error = err.text.trim().split("\n").pop() || "The settings couldn't be read"; return }
            root.error = ""
            // The same list again would draw every row anew
            if (out.text === root.last) return
            root.last = out.text
            root.pages = JSON.parse(out.text).pages
            root.loaded()
        }
    }
}
