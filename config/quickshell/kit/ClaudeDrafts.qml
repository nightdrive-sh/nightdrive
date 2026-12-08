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
