import QtQuick
import Quickshell
import Quickshell.Io

// The folders Claude uses without asking (#6069), as Settings › Claude › Access has them: read and written with the
// desktop's own `nightdrive mcp access`, so the sidebar's menu here and Settings show the same choice at once. There is
// no IPC call nor `notes` command for it: only the user gives it, with a click here or there.
Item {
    id: root
    property var paths: []                  // those in force: a folder renamed or made anew since isn't
    signal failed(string why)
    readonly property string nd: Quickshell.shellDir + "/../../../bin/nightdrive"

    // The folder the permission comes from: the path itself, the one above it, or "" for none
    function from(path) {
        if (paths.indexOf(path) >= 0) return path
        return paths.find(p => path.startsWith(p + "/")) || ""
    }
    function refresh() { if (reader.running) reader.again = true; else reader.running = true }
    function set(path, on) {
        queue = queue.concat([["option", "notes", "folders", on ? "add" : "remove", path]])
        next()
    }

    property var queue: []                  // one write at a time, in the order asked
    function next() {
        if (writer.running || !queue.length) return
        writer.command = [nd, "mcp", "access"].concat(queue[0])
        queue = queue.slice(1)
        writer.running = true
    }
    Process {
        id: writer
        stderr: StdioCollector { id: why }
        onExited: code => {
            if (code !== 0) root.failed(why.text.trim().replace(/^access: /, "") || "The choice couldn't be saved.")
            root.refresh()
            Qt.callLater(root.next)         // once this one is down
        }
    }
    Process {
        id: reader
        property bool again: false
        command: [root.nd, "mcp", "access", "free", "notes"]
        stdout: StdioCollector { onStreamFinished: { try { root.paths = JSON.parse(text) } catch (e) { root.paths = [] } } }
        onRunningChanged: if (!running && again) { again = false; running = true }
    }
    FileView {
        path: Quickshell.env("HOME") + "/.config/nightdrive/claude-access.json"
        watchChanges: true; printErrors: false
        onFileChanged: { reload(); root.refresh() }
    }
    Component.onCompleted: refresh()
}
