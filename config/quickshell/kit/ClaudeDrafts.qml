import QtQuick

// What is written stays with its thread (#4764), for ClaudeThread: Tasks' task page and its project manager have one
// field each, and the words and pictures written for one task went with the next one opened, where ⏎ sent them to its
// session. moveTo(where) keeps the field's under the thread left and puts back the new one's; all is every thread's,
// the one on show too (ViewKeep keeps it over a reload), and keep(all) puts them back, the one on show's into the field.
QtObject {
    id: keeper
    required property var field         // the thread's TextEdit
    required property var pastes        // its ClaudePaste: the pictures and files with the words
    property var drafts: ({})           // where => { text, files }: every thread's but the one on show
    property string at: ""              // whose the field's words are

    readonly property var all: {
        const d = Object.assign({}, drafts)
        if (field.text !== "" || pastes.files.length) d[at] = { text: field.text, files: pastes.files }
        return d
    }
    function moveTo(where) {
        const d = Object.assign({}, drafts)
        if (field.text !== "" || pastes.files.length) d[at] = { text: field.text, files: pastes.files }
        else delete d[at]
        show(d, where)
        field.cursorPosition = field.length
    }
    // Words given back (an edit that failed, #4773): after what is written there, in the field or the thread's draft
    function giveBack(where, text) {
        if (where === at) {
            field.text = field.text.trim() ? field.text.replace(/\s+$/, "") + "\n\n" + text : text
            field.cursorPosition = field.length
            return
        }
        const d = Object.assign({}, drafts), was = d[where] || { text: "", files: [] }
        d[where] = Object.assign({}, was, { text: was.text.trim() ? was.text.replace(/\s+$/, "") + "\n\n" + text : text })
        drafts = d
    }
    // What the last window left (AppDraft, #5048): each beside what its thread has by now, never in its place
    function add(saved) {
        for (const where in saved || {}) {
            const s = saved[where], now = all[where] || { text: "", files: [] }
            if (s.text && now.text.indexOf(s.text) < 0) giveBack(where, s.text)
            const files = (s.files || []).filter(f => !now.files.some(x => x.path === f.path))
            if (!files.length) continue
            if (where === at) { pastes.files = pastes.files.concat(files); continue }
            const d = Object.assign({}, drafts), was = d[where] || { text: "", files: [] }
            d[where] = { text: was.text, files: was.files.concat(files) }
            drafts = d
        }
    }
    function keep(saved, where) { show(Object.assign({}, saved || {}), where) }
    function show(d, where) {
        const mine = d[where] || null
        delete d[where]
        drafts = d
        at = where
        pastes.files = mine ? mine.files || [] : []
        field.text = mine ? mine.text || "" : ""
    }
}
