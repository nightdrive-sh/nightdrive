import QtQuick

// The writing window's message is saved in Drafts while it is written (#3660): a few seconds after typing stops, and
// at least every half minute while it doesn't, so a crash or Quickshell's reload (Mail runs from ~/dotfiles, and a
// save there reloads it) loses little. Nothing here takes the keyboard or waits on the typing: an edit only restarts
// a timer, and the save runs in the background (lib/compose.py).
// Every save replaces the copy before it (draft_id), so one message has one draft (#3625). Saves go one at a time,
// this window's own (⌘S, closing) too, through write(): a save started before the last one answered would replace
// the copy before that, and leave two. Send and throwing away wait for a save under way with after(), to act on the
// newest copy.
// Each copy has its id before it is made (composer.copies), so one whose save was cut off from Mail (a reload, a kill)
// is known to the next save, Send or window, which takes it away too (#5049, lib/filing.py).
Item {
    id: auto
    required property var composer      // Compose.qml
    required property var mailer        // Notmuch.qml
    required property var outbox        // Outbox.qml: a message it holds (#5047) is kept there until a save of it succeeds
    readonly property int pause: 5000   // ms after the last edit
    readonly property int most: 30000   // ms at most between an edit and its save

    property bool on: false             // while the window is open
    property bool busy: false           // a save under way
    property bool gone: false           // the draft left Drafts elsewhere (sent, thrown away, replaced by Claude)
    property int session: 0             // one per opening of the window: a late answer doesn't touch the next message
    property string saved: ""           // the fields as last saved (or as opened), its copies in Drafts left out
    property var waiting: []            // after()'s, until the save answers
    property string lastId: ""          // the copy the last save made, for which opening, and whether it was a save
    property int lastSession: 0         // while writing
    property bool lastAuto: false
    signal first()                      // a message's first copy: the main window's list shows it
    signal failed(string error)
    signal settled()                    // no save under way or waiting: Mail without its windows may quit
    readonly property bool idle: !busy && waiting.length === 0

    function snap() { const f = composer.fields(); delete f.draft_id; delete f.copies; return JSON.stringify(f) }
    // The window opens on a message (Writing.qml has filled it): what it holds now is nothing new.
    function begin() {
        session++; saved = snap(); gone = false; composer.autoSaved = false; on = true
        quiet.stop(); due.stop()
    }
    function end() { on = false; quiet.stop(); due.stop() }
    function edited() {
        if (!on || gone && !outbox.held) return
        quiet.restart()
        if (!due.running) due.start()
    }
    Timer { id: quiet; interval: auto.pause; onTriggered: auto.save() }
    Timer { id: due; interval: auto.most; onTriggered: auto.save() }

    function save() {
        quiet.stop(); due.stop()
        if (!on || gone && !outbox.held) return
        if (busy) { quiet.restart(); return }
        if (gone) { outbox.keep(composer.fields()); return }
        if (snap() === saved && !composer.copies.length || composer.draftId === "" && composer.untouched()) return
        const f = composer.fields(); f.autosave = true
        const firstCopy = composer.draftId === ""
        write(f, (r, here) => {
            if (here && r.gone) gone = true
            if (here && (r.error || r.warning)) failed(r.error || r.warning)
            if (!r.error && firstCopy) first()
        })
    }

    // A save of f, replacing the copy it names (or the newest, when one was under way). done(r, here) gets compose.py's
    // answer, after the window's fields know the new copy. here: the window is still on this message; when not, the
    // answer is nothing to do with what it shows (a draft_id taken from it had the next message replace this one, #4711).
    function write(f, done) {
        const s = session, mine = !!f.autosave
        const shown = Object.assign({}, f); delete shown.draft_id; delete shown.copies; delete shown.autosave
        const copy = { id: outbox.newId() + "@" + (composer.from.address.split("@")[1] || "localhost"), auto: mine }
        f.copies = composer.copies; f.new_id = copy.id
        composer.copies = f.copies.concat([copy])
        after(id => {
            if (id) f.draft_id = id
            const before = f.draft_id || ""
            // Kept in the outbox first, as Drafts may fail it again; not while a save is under way, or its file would be
            // back after that save. compose.py takes the file away once the copy is in Drafts, even if Mail is killed.
            if (s === session && outbox.held) {
                outbox.keep(Object.assign({ draft_id: before, copies: f.copies.concat([copy]) }, shown))
                f.job = outbox.held.id
            }
            busy = true
            mailer.compose(["draft"], r => {
                busy = false
                lastId = r.error ? "" : r.id; lastSession = s; lastAuto = mine
                // Saved, it replaced every copy before it; not saved, it isn't there. Without an answer it may be
                if (s === session && !r.lost) {
                    const at = composer.copies.findIndex(c => c.id === copy.id)
                    composer.copies = composer.copies.filter((c, i) => i > at || r.error && i < at)
                }
                if (!r.error && s === session) {
                    outbox.release()
                    composer.draftId = r.id; saved = JSON.stringify(shown); gone = false
                    // A copy only this file saved is still the writer's to throw away; one they saved is kept.
                    composer.autoSaved = mine && (composer.autoSaved || before === "") && f.copies.every(c => c.auto)
                }
                done(r, s === session)
                flush()
                if (idle) settled()
            }, JSON.stringify(f))
        })
    }
    // fn(id, auto) at once, or once the save under way answers: id is the copy it made ("" when none or it failed),
    // auto whether it was a save while writing. Only a copy of the message open when after() was called counts: the
    // window may have closed and opened on another meanwhile.
    function after(fn) {
        if (!busy) { fn("", false); return }
        const s = session
        waiting = waiting.concat([{ s: s, fn: fn }])
    }
    function flush() {
        while (!busy && waiting.length) {
            const w = waiting[0]; waiting = waiting.slice(1)
            const mine = w.s === lastSession
            w.fn(mine ? lastId : "", mine && lastAuto)
        }
    }

    Connections { target: auto.composer.to; function onTextChanged() { auto.edited() } }
    Connections { target: auto.composer.cc; function onTextChanged() { auto.edited() } }
    Connections { target: auto.composer.bcc; function onTextChanged() { auto.edited() } }
    Connections { target: auto.composer.subject; function onTextChanged() { auto.edited() } }
    Connections { target: auto.composer.bodyEdit; function onTextChanged() { auto.edited() } }
    Connections {
        target: auto.composer
        function onAttachmentsChanged() { auto.edited() }
        function onAccountChanged() { auto.edited() }
    }
}
