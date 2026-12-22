import QtQuick
import "notes.js" as Notes

// Your own notes on messages (#5670, lib/mailnotes.py keeps them): read for the window, the message windows and the
// search, written, edited and deleted, each a step ⌘Z takes back. What is being written is kept here too (open), not
// in the field: a sync's new message makes the thread's parts anew, and another thread may be read meanwhile, and the
// text is there again after either. shell.qml has it on the disk until it is saved (AppDraft).
QtObject {
    id: book
    required property var win
    readonly property var nm: win.mailer
    readonly property string script: nm.composer.replace(/compose\.py$/, "mailnotes.py")

    property var list: []               // [{ id, message, text, created, updated }], oldest first
    property string read: ""            // the list as it was read: the same again makes no field or tile anew
    property int asked: 0
    signal changed()

    function of(message) { return list.filter(n => n.message === message) }
    function get(id) { return list.find(n => n.id === id) || null }
    function load(then) {
        const mine = ++asked
        nm.python(script, ["list", "--json"], r => {
            if (mine === asked && !r.error) {
                const now = JSON.stringify(r.notes)
                if (now !== read) { read = now; list = r.notes; changed() }
            } else if (r.error) console.warn("Mail's notes: " + r.error)
            if (then) then()
        })
    }
    // The search with the messages whose notes have its words (Search.qml)
    function query(text) { return Notes.query(text, list, nm.idQuery) }

    // The notes being written: { key: { message, note, text, was } }, note "" for a new one; was: the note's
    // text as the field opened
    property var open: ({})
    function key(message, note) { return (note || "") + " " + message }
    function writing(message, note) { return open[key(message, note)] || null }
    function begin(message, note) {
        if (writing(message, note)) return
        const n = note ? get(note) : null
        if (note && !n) return
        type(message, note, n ? n.text : "", n ? n.text : "")
    }
    function type(message, note, text, was) {
        const o = writing(message, note)
        open = Object.assign({}, open, { [key(message, note)]: { message: message, note: note || "", text: text, was: was ?? (o ? o.was : "") } })
    }
    function cancel(message, note) {
        const o = Object.assign({}, open)
        delete o[key(message, note)]
        open = o
    }
    // For the disk: what would be lost, null when nothing. A field opened and left as it was isn't
    readonly property var unsaved: {
        const l = Object.keys(open).map(k => open[k]).filter(o => {
            const n = o.note ? get(o.note) : null
            return o.text.trim() !== "" && (!n || n.text !== o.text)
        })
        return l.length ? l : null
    }
    // Back from the disk. After a crash or a closed window the way to it is offered, as its thread may be anywhere
    function putBack(l, reloaded) {
        for (const o of l) type(o.message, o.note, o.text, o.was || "")
        if (!reloaded && l.length)
            win.say("A note you were writing is kept", { actions: [{ label: "Show", run: () => win.openMessage(l[0].message, null) }] })
    }

    // The field's save. The field closes at once, so nothing typed or Esc comes between it and a save that waits in
    // Mail's queue; a save that fails opens it again with the text
    function save(message, note, done) {
        const o = writing(message, note), old = note ? get(note) : null
        if (!o) return
        cancel(message, note)
        if (done) done()
        const text = o.text.trim()
        // Emptied: a note's text taken away is the note taken away; nothing written is nothing to save
        if (text === "") { if (old) remove(note); return }
        if (old && old.text === text) return
        const failed = () => {
            const now = writing(message, note)
            type(message, note, now && now.text.trim() !== "" ? o.text + "\n\n" + now.text : o.text, o.was)
        }
        const added = r => ({ text: "Note added", undo: end => ask("change", { note: r.id, was: r.text, text: null }, end) })
        if (!note) { run("add", { message: message, text: o.text }, added, failed); return }
        // Changed or deleted elsewhere since the field opened (o.was): what was written becomes a note beside that
        run("change", { note: note, was: o.was, text: o.text, message: message },
            r => r.id === note ? { text: "Note edited", undo: end => ask("change", { note: note, was: r.text, text: o.was }, end) }
                               : Object.assign(added(r), { text: "The note was changed elsewhere: yours was added beside it" }), failed)
    }
    function remove(note) {
        const n = get(note)
        if (n) run("change", { note: note, was: n.text, text: null },
                   r => ({ text: "Note deleted", undo: end => ask("restore", r, end) }))
    }
    // In Mail's queue of steps, so ⌘Z right after takes back this one (Steps.qml). step(answer): the step it makes
    function run(cmd, what, step, failed) {
        const steps = win.operations.steps
        steps.queue(next => call(cmd, what, r => {
            if (r.error) { win.say(r.error, { danger: true }); if (failed) failed() }
            else steps.done(step(r))
            load(next)
        }))
    }
    function ask(cmd, what, end) { call(cmd, what, r => load(() => end(r.error || ""))) }
    // Texts go on stdin, not on a command line every process can read
    function call(cmd, what, done) {
        const add = cmd === "add"
        nm.python(script, [cmd, "--json"].concat(add ? ["--", what.message, "-"] : []), done, add ? what.text : JSON.stringify(what))
    }
}
