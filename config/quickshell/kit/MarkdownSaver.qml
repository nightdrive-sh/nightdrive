import QtQuick
import Quickshell.Io

// Writes a Markdown editor's text (MarkdownEditor.qml) to its file through the app's command, one save at a time:
// `COMMAND write --json --md5 MD5 [--expect MD5] ID` (Notes' `notes write`, Story's `story -p PROJECT write`). The text
// goes on stdin, so nothing in it can be read as an option, and with --expect the MD5 of the text the editor started
// from: a save elsewhere meanwhile (Apostrophe, Claude) is reported as a conflict (exit status 3), never written over
// unasked. The answer is JSON with the file's new md5. A save asked for while one runs waits for it and then writes the
// latest text: saving often stays one write at a time.
// keepAside runs `COMMAND create --json TITLE`, discard `COMMAND discard --json --expect MD5 ID`: an app that uses
// neither needn't have them.
Item {
    id: root
    // The app's command, by its path, or a list: the command and the arguments that go before each subcommand
    required property var command
    // From save() until the write has answered: set at once, not when the process has started, so a window quitting
    // right after a save waits for it (shell.qml) rather than leaving the command an empty stdin
    property bool writing: false
    readonly property bool busy: writing || pending !== null

    // id: the note's; text: the whole note; base: what the editor started from (null: write over whatever is there)
    signal saved(string id, string text, var note)
    signal conflict(string id, string text)
    signal failed(string id, string message)
    signal setAside(string id, var note)      // keepAside's new note
    signal discarded(string id, bool gone)    // discard's: false when the note was kept (saved elsewhere meanwhile)

    property var pending: null               // the save asked for while one was running: the latest only
    function save(id, text, base) {
        const job = { id: id, text: text, expect: base === null ? null : Qt.md5(base) }
        if (writing) { pending = job; return }
        start(job)
    }

    // Text that can't go into its file (changed elsewhere, and the window is closing): a new file of its own, so nothing
    // written is lost. create names it after the title and puts the title on top.
    function keepAside(id, title, text) {
        const job = { id: id, text: text, aside: title + " (not saved)" }
        if (writing) { pending = job; return }
        start(job)
    }

    // A new note left empty (Notes' NoteEditor): deleted, only while the file still has base, the text last read or written
    function discard(id, base) {
        const job = { id: id, discard: true, expect: Qt.md5(base) }
        if (writing) { pending = job; return }
        start(job)
    }

    function start(job) {
        writing = true
        proc.job = job
        // --md5: the command writes only this text, whole; a stdin cut short is refused, not written
        proc.command = [].concat(command, job.discard ? ["discard", "--json", "--expect", job.expect, job.id]
            : job.aside ? ["create", "--json", job.aside]
            : ["write", "--json", "--md5", Qt.md5(job.text)]
                .concat(job.expect === null ? [] : ["--expect", job.expect], [job.id]))
        proc.stdinEnabled = true
        proc.running = true
    }

    Process {
        id: proc
        property var job: null
        onStarted: { write(job.text || ""); stdinEnabled = false }   // the end of stdin ends the read
        stdout: StdioCollector { id: out }
        stderr: StdioCollector { id: err }
        onExited: code => {
            const job = proc.job
            let note = null
            if (code === 0) try { note = JSON.parse(out.text) } catch (e) {}
            if (job.discard) root.discarded(job.id, code === 0)
            else if (note && job.aside) root.setAside(job.id, note)
            else if (note) root.saved(job.id, job.text, note)
            else if (code === 3) root.conflict(job.id, job.text)
            // The command's own words, the last line: the rest is a traceback, if anything
            else root.failed(job.id, err.text.trim().split("\n").pop() || "It wasn't saved: the app's log says why.")
            const next = root.pending
            root.pending = null
            root.writing = false
            if (next) {
                // The waiting save started from what this one wrote, if this one wrote: its check is against that
                if (note && !job.aside && !job.discard && next.id === job.id && next.expect) next.expect = note.md5
                root.start(next)
            }
        }
    }
}
