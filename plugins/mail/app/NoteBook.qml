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

    // The notes being written: { key: { message, note, text } }, note "" for a new one
    property var open: ({})
    function key(message, note) { return (note || "") + " " + message }
    function writing(message, note) { return open[key(message, note)] || null }
    function begin(message, note) {
        if (writing(message, note)) return
        const n = note ? get(note) : null
        if (note && !n) return
        type(message, note, n ? n.text : "")
    }
    function type(message, note, text) {
        open = Object.assign({}, open, { [key(message, note)]: { message: message, note: note || "", text: text } })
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
        for (const o of l) type(o.message, o.note, o.text)
        if (!reloaded && l.length)
            win.say("A note you were writing is kept", { actions: [{ label: "Show", run: () => win.openMessage(l[0].message, null) }] })
    }

    // The field's save. It closes once the note is on the disk, so a failure leaves the text where it was
    property var saving: ({})
    function save(message, note, done) {
        const o = writing(message, note), k = key(message, note)
        if (!o || saving[k]) return
        const old = note ? get(note) : null
        // Emptied: a note's text taken away is the note taken away; nothing written is nothing to save
        if (o.text.trim() === "") { if (old) { remove(note); cancel(message, note) } else cancel(message, note); if (done) done(); return }
        if (old && old.text === o.text.trim()) { cancel(message, note); if (done) done(); return }
        saving[k] = true
        // Deleted on the way (another window, the Hub's sync): what was written becomes a new note rather than nothing
        const args = note && old ? ["edit", "--json", "--", note, "-"] : ["add", "--json", "--", message, "-"]
        run(args, o.text, r => {
            delete saving[k]
            if (r.error) return
            // Typed on while it was saved: the field stays open with the rest
            const last = writing(message, note)
            if (last && last.text !== o.text) { if (!note) { cancel(message, ""); type(message, r.id, last.text) } }
            else { cancel(message, note); if (done) done() }
        }, r => old ? { text: "Note edited", undo: end => ask(["edit", "--json", "--", note, "-"], old.text, end) }
                    : { text: "Note added", undo: end => ask(["delete", "--json", "--", r.id], null, end) })
    }
    function remove(note) {
        run(["delete", "--json", "--", note], null, null,
            r => ({ text: "Note deleted", undo: end => ask(["restore", "--json"], JSON.stringify(r), end) }))
    }
    // In Mail's queue of steps, so ⌘Z right after takes back this one (Steps.qml)
    function run(args, input, done, step) {
        const steps = win.operations.steps
        steps.queue(next => nm.python(script, args, r => {
            if (r.error) win.say(r.error, { danger: true })
            else steps.done(step(r))
            load(() => { if (done) done(r); next() })
        }, input === null ? undefined : input))
    }
    function ask(args, input, end) {
        nm.python(script, args, r => load(() => end(r.error || "")), input === null ? undefined : input)
    }
}
