import QtQuick
import Quickshell.Io

// The window's changes to a story, each through story.py as a terminal or Claude would make them (lib/tree.py): a
// story made, a file made, renamed, moved, trashed or put back. One at a time: a key pressed again while one runs does nothing.
// then gets the command's JSON answer, failed its words for the window's toast.
Item {
    id: root
    required property QtObject store
    property bool running: false

    function newProject(name, then, failed) { run(store.command.concat(["new", "--json", "--", name]), then, failed) }
    // under: the last under that row; after: right after it; neither: last at the top
    function create(title, under, after, then, failed) {
        const where = under ? ["--under", under] : after ? ["--after", after] : []
        run(store.inProject.concat(["create", "--json"], where, ["--", title]), then, failed)
    }
    // A group's own text made (its note), to write in
    function note(id, then, failed) { run(store.inProject.concat(["note", "--json", "--", id]), then, failed) }
    function rename(id, title, then, failed) { run(store.inProject.concat(["rename", "--json", "--", id, title]), then, failed) }
    // how: up, down, in, out
    function move(id, how, then, failed) { run(store.inProject.concat(["move", "--json", "--" + how, "--", id]), then, failed) }
    function trash(id, then, failed) { run(store.inProject.concat(["trash", "--json", "--", id]), then, failed) }
    // r: trash's answer, which has the trash's names and the place the file had
    function restore(r, then, failed) {
        run(store.inProject.concat(["restore", "--json", "--under", r.under, "--index", String(r.index), "--", r.id],
            r.names), then, failed)
    }

    function run(command, then, failed) {
        if (running) return
        running = true
        job.then = then
        job.failed = failed
        job.command = command
        job.running = true
    }

    Process {
        id: job
        property var then: null
        property var failed: null
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            let answer = null
            if (code === 0) try { answer = JSON.parse(out.text) } catch (e) { code = -1 }
            try {
                if (code !== 0) job.failed(err.text.trim().split("\n").pop() || "That didn't work (story log has more).")
                else job.then(answer)
            } finally {
                root.running = false
            }
        }
    }
}
