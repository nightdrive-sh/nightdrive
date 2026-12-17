import QtQuick
import Quickshell
import Quickshell.Io
import "Format.js" as Format

// m: the marked files, or the picked one, attached to a new message in Mail (`nightmail new FILE…`; a message already
// being written takes them instead). A mail can't carry a folder: the folders among them are left out with a word to
// compress them first (z), and folders alone send nothing. Mail is a plugin of its own, so its command may be missing.
// More than attachMax files are refused with the same word to compress them: thousands of paths in argv pass ARG_MAX,
// and a process that doesn't start says nothing (#4868); no message carries that many anyway.
QtObject {
    id: root
    required property var app             // FilesWindow: marked, picked, say()
    readonly property string nightmail: Quickshell.env("HOME") + "/.local/bin/nightmail"
    readonly property int attachMax: 100

    function send() {
        if (app.trashShown || runner.running || app.readOnly()) return
        const rows = app.marked.length ? app.marked : app.picked ? [app.picked] : []
        if (!rows.length) return
        const files = rows.filter(r => !r.dir).map(r => r.path)
        const folders = rows.length - files.length
        if (!files.length) {
            app.say(folders === 1 ? "A folder can't be attached: compress it first (z)" : "Folders can't be attached: compress them first (z)", true)
            return
        }
        // Mail takes the paths over IPC as text, where a byte that isn't UTF-8 is lost and the file not found (#4895)
        const raw = files.find(f => Format.raw(f))
        if (raw !== undefined) {
            app.say("“" + Format.base(raw) + "” has a name that isn't UTF-8, which Mail can't attach: rename it first (r)", true)
            return
        }
        if (files.length > attachMax) {
            app.say("Too many files for one message (" + files.length + "): compress them first (z)", true)
            return
        }
        left = folders
        began = false
        // Through bash, so a Mail that isn't there answers 127 as a missing command would
        runner.command = ["bash", "-c", '[[ -x $0 ]] || exit 127; exec "$0" new -- "$@"', nightmail].concat(files)
        runner.running = true
    }

    property int left: 0                 // the folders left out, for the word once Mail has the files
    property bool began: false
    readonly property Process runner: Process {
        stderr: StdioCollector { id: err }
        onStarted: root.began = true
        // Never started: running goes false with no started before it, and no exited after (Ops.qml)
        onRunningChanged: if (!running && !root.began) root.app.say("Couldn't start Mail to take the files", true)
        onExited: code => {
            // 127: Mail isn't installed; 2: a file it couldn't take, its own words say which
            if (code === 127) { root.app.say("Mail isn't installed: nightdrive apps install mail", true); return }
            if (code !== 0) { root.app.say(err.text.trim().replace(/^nightmail: /, "") || "Mail couldn't take the files", true); return }
            root.app.marks = ({})             // done with them, as a compress is
            if (root.left) root.app.say("Left out " + (root.left === 1 ? "a folder" : root.left + " folders") + ": compress first (z) to send one")
        }
    }
}
