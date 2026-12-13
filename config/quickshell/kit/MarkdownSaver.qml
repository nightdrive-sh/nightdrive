import QtQuick
import Quickshell.Io

// Writes a Markdown editor's text (MarkdownEditor.qml) to its file through the app's command, one save at a time:
// `COMMAND write --json --md5 MD5 [--expect MD5] ID` (Notes' `notes write`, Story's `story -p PROJECT write`). The text
// goes on stdin, so nothing in it can be read as an option, and with --expect the MD5 of the text the editor started
// from: a save elsewhere meanwhile (Apostrophe, Claude) is reported as a conflict (exit status 3), never written over
// unasked. The answer is JSON with the file's new md5. What is asked for while one runs waits in the queue, a file's
// latest text alone: saving often stays one write at a time, and no file's save takes another's place (#4772).
// withBase (Tasks' note, #5003): a save sends the text it started from too, stdin then JSON {"text", "base"} and the
// arguments --with-base: the command merges in what changed in the file meanwhile, by lines, and answers with the
// file's text as written ("text") when that isn't the one sent; lines both changed are still a conflict (exit 3).
// save()'s keep (Keep mine) adds --keep-mine: the same merge, the text's lines where they clash.
// keepAside runs `COMMAND create --json --md5 MD5 [ARGS] TITLE`, the text on stdin, discard `COMMAND discard --json --expect MD5
// ID`: an app that uses neither needn't have them. create with --md5 makes a text's file once: asked again (putBack),
// the file that has it already is its answer, as write takes a text its file already has (#5084).
Item {
    id: root
    // The app's command, by its path, or a list: the command and the arguments that go before each subcommand. A job
    // keeps the one it was asked with (Story's has the story in it, and another may be open by its turn).
    required property var command
    property int timeLimit: 15000            // ms a command may take: a stuck one fails, and the next gets its turn
    property bool withBase: false            // the command merges from the text a save started from (above)
    // From save() until nothing runs or waits, never false in between: a window that quits once it is false (shell.qml)
    // would leave the waiting text unwritten. Set at once, not when the process has started, for the same reason.
    property bool writing: false
    readonly property bool busy: writing

    // id: the note's; text: the whole note; base: what the editor started from (null: write over whatever is there)
    signal saved(string id, string text, var note)
    signal conflict(string id, string text)
    // text: what a save didn't write, null for keepAside's, and when a later save of the file waits (it has it all)
    signal failed(string id, string message, var text)
    signal setAside(string id, var note)      // keepAside's new note
    signal discarded(string id, bool gone)    // discard's: false when the note was kept (saved elsewhere meanwhile)

    property var queue: []                   // the jobs waiting, in turn
    property var current: null               // the process of the one running
    // The jobs not answered yet, the running one first. Its process goes with the window a reload replaces, the file
    // written or not, so an app keeps these over it (MarkdownEditor.unsaved, AppKeep) and the new window asks again (#5080)
    property var pending: []
    function putBack(jobs) {
        // In their order: the first may be written already, and the one after it in the same file then starts from that
        for (const j of jobs) ask(Object.assign({}, j, j.kind === "save" && j.expect === undefined ? { expect: Qt.md5(j.base) } : {}))
    }
    function save(id, text, base, keep) {
        ask({ kind: "save", id: id, text: text, base: base, expect: base === null ? null : Qt.md5(base), keep: !!keep })
    }

    // Text that can't go into its file (changed elsewhere, and the window is closing or shows another file): a new file
    // of its own, so nothing written is lost. create names it after the title and puts the title on top. args: the app's own for create (Notes: the note's folder).
    function keepAside(id, title, text, args) {
        ask({ kind: "aside", id: id, text: text, title: title + " (not saved)", args: args || [] })
    }

    // A new note left empty (Notes' NoteEditor): deleted, only while the file still has base, the text last read or written
    function discard(id, base) { ask({ kind: "discard", id: id, text: "", expect: Qt.md5(base) }) }

    // The file's latest save still to be answered, { text, base }, or null: its file doesn't have the text yet
    function unanswered(id) {
        const like = { kind: "save", id: id, command: [].concat(command) }
        return queue.find(j => same(j, like)) || (current && same(current.job, like) ? current.job : null)
    }

    function merging(job) { return withBase && job.kind === "save" && job.base !== null && job.base !== undefined }
    function sameFile(a, b) { return a.id === b.id && a.command.join("\n") === b.command.join("\n") }
    function same(a, b) { return a.kind === b.kind && sameFile(a, b) }

    function ask(job) {
        if (!job.command) job.command = [].concat(command)     // one put back has its own
        if (job.kind === "aside") {
            // Each text is kept, once: asked again for the same one (⌘Q twice) it would be in two files
            if ((current ? [current.job] : []).concat(queue).some(j => same(j, job) && j.text === job.text)) return
        } else {
            const i = queue.findIndex(j => same(j, job))
            if (i >= 0) {
                // Keep mine was waiting: the text after it goes over the other's as well
                if (queue[i].expect === null) job.expect = null
                if (queue[i].keep) job.keep = true
                queue.splice(i, 1)
            }
        }
        queue.push(job)
        if (!writing) { writing = true; next() } else tell()
    }
    function tell() { pending = (current ? [current.job] : []).concat(queue) }

    function next() {
        const job = queue.shift()
        if (!job) { current = null; tell(); writing = false; return }
        // --md5: the command writes only this text, whole; a stdin cut short is refused, not written
        const args = job.kind === "discard" ? ["discard", "--json", "--expect", job.expect, job.id]
            : job.kind === "aside" ? ["create", "--json", "--md5", Qt.md5(job.text)].concat(job.args, [job.title])
            : ["write", "--json", "--md5", Qt.md5(job.text)]
                .concat(job.expect === null ? [] : ["--expect", job.expect], merging(job) ? ["--with-base"].concat(job.keep ? ["--keep-mine"] : []) : [], [job.id])
        current = runner.createObject(root, { job: job, command: job.command.concat(args) })
        tell()
        limit.restart()
        current.running = true
    }

    // The running job's answer: code its exit status, -1 when it has none (it didn't start, or took too long)
    function answer(job, code, out, message) {
        limit.stop()
        let note = null
        if (code === 0) try { note = JSON.parse(out) } catch (e) {}
        // The file's jobs that wait started from what this one wrote, if it wrote: their check is against that
        // With withBase their base is the text this one sent, which the editor went on from: what the command merged
        // in besides is in the file for their merge to keep
        if (note && job.kind === "save")
            for (const j of queue) if (sameFile(j, job) && j.expect) { j.expect = note.md5; if (withBase && j.base !== null) j.base = job.text }
        const later = job.kind === "save" && queue.some(j => same(j, job))
        if (job.kind === "discard") discarded(job.id, code === 0)
        else if (note && job.kind === "aside") setAside(job.id, note)
        else if (note) saved(job.id, job.text, note)
        // With a later save waiting, that one's answer says it, with the text as it is by then
        else if (code === 3 && job.kind === "save") { if (!later) conflict(job.id, job.text) }
        else failed(job.id, message || "It wasn't saved: the app's log says why.", job.kind === "save" && !later ? job.text : null)
        next()      // last: what the handlers asked for (keepAside) waits in the queue, writing still true
    }

    // A process for each job, so that one that can't be ended (a disk that doesn't answer) holds up no other
    Component {
        id: runner
        Process {
            id: proc
            required property var job
            property bool answered: false
            function settle(code, message) {
                if (answered) return
                answered = true
                root.answer(job, code, out.text, message)
            }
            stdinEnabled: true
            onStarted: {
                write(root.merging(job) ? JSON.stringify({ text: job.text, base: job.base }) : job.text)
                stdinEnabled = false        // the end of stdin ends the read
            }
            stdout: StdioCollector { id: out }
            stderr: StdioCollector { id: err }
            // The command's own words, the last line: the rest is a traceback, if anything
            onExited: code => { settle(code, err.text.trim().split("\n").pop()); destroy() }
            // Not running and no exit: it never started
            onRunningChanged: if (!running && !answered) { settle(-1, "Not saved: " + command[0] + " couldn't be started"); destroy() }
        }
    }
    Timer {
        id: limit
        interval: root.timeLimit
        onTriggered: {
            const p = root.current
            p.signal(9)        // it goes when it can (onExited), its answer no longer waited for
            p.settle(-1, "Not saved: " + p.job.id + " took too long to write")
        }
    }
}
