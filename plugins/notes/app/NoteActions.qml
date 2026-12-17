import QtQuick
import Quickshell.Io

// The window's changes to a note as a whole, each through the notes command as Claude's tools make them, so the window,
// a terminal and Claude rename, move and trash a note the same way (lib/rename.py, folders.py, notes.py trash) and undo
// it the same way: rename and its undo unrename, move and a move back, trash and its undo restore. One at a time, and one
// asked for while another runs is dropped: the window asks through its queue (shell.qml's whenSaved), never directly. then gets the command's JSON answer, failed its words for the window's toast.
Item {
    id: root
    required property string command          // the plugin's bin/notes, by its path
    // From run() until its answer has been handed on: the window's next change (shell.qml's queue) waits for then()
    // to have run, which job.running alone doesn't say
    property bool running: false

    function rename(id, title, then, failed) { run(["rename", "--json", "--", id, title], then, failed) }
    // r: rename's answer, which holds what puts it back
    function unrename(r, then, failed) {
        run(["unrename", "--json", "--expect", r.md5, "--", r.id, r.old_id, r.old_head], then, failed)
    }
    // The file named after the note's title, if it was named after was (a note left in the editor)
    function refile(id, was, then, failed) { run(["refile", "--json", "--", id, was], then, failed) }
    function trash(id, then, failed) { run(["trash", "--json", id], then, failed) }
    // names: trash's answer's names in the trash. restore prints no JSON: then gets null
    function restore(names, then, failed) { run(["restore", "--"].concat(names), then, failed, true) }

    // Folders (lib/folders.py): a note into one ("" the top; one not there yet is made), its undo the move back
    // (r: move's answer); a folder made, and an empty one taken away
    function move(id, folder, then, failed) { run(["move", "--json", "--", id, folder], then, failed) }
    function unmove(r, then, failed) { run(["move", "--json", "--", r.id, r.old_folder], then, failed) }
    function mkdir(folder, then, failed) { run(["mkdir", "--json", "--", folder], then, failed) }
    function rmdir(folder, then, failed) { run(["rmdir", "--json", "--", folder], then, failed) }

    function run(args, then, failed, plain) {
        if (running) return
        running = true
        job.then = then
        job.failed = failed
        job.plain = !!plain
        job.command = [command].concat(args)
        job.running = true
    }

    Process {
        id: job
        property var then: null
        property var failed: null
        property bool plain: false
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            let answer = null
            if (code === 0 && !plain) try { answer = JSON.parse(out.text) } catch (e) { code = -1 }
            // The last line: notes.py's message, after anything the shell printed on the way
            try {
                if (code !== 0) failed(err.text.trim().split("\n").pop() || "That didn't work (notes log has more).")
                else then(answer)
            } finally {
                root.running = false
            }
        }
    }
}
