import QtQuick

// What failed after it left a ClaudeThread, as its ClaudeOutbox (target) tells (#4773): a changed queued message's new
// words, which the field had been emptied of, come back to it (being changed again while the old ones still wait in
// the queue), or after what is written there, or to the draft of the thread they were for when another shows; a failed
// answer lets the question card's Allow and Deny work again, as the same ask stays and only a new one would.
Connections {
    id: failed
    required property var thread
    required property var field
    required property var pastes        // ClaudePaste
    required property var keeper        // ClaudeDrafts
    required property var card          // ClaudePermit
    ignoreUnknownSignals: true
    // While another queued line is being changed, words given back would become part of its change: they wait for it
    property var held: []               // [{ key, text }]

    function onEditFailed(key, old, text) {
        if (!text) return                   // taking it away failed: it stays queued, nothing lost
        if (key === thread.where && thread.editing) { held = held.concat([{ key: key, text: text }]); return }
        if (key === thread.where && field.text.trim() === "" && !pastes.files.length && thread.queuedAt(old, -1) >= 0) {
            field.text = text
            field.cursorPosition = field.length
            thread.editing = old
        }
        else keeper.giveBack(key, text)
    }
    function onAnswerFailed(key) { if (key === thread.where) card.failed() }

    // Later: submit() and a change of thread empty the field after the change ends
    function release() {
        if (thread.editing || !held.length) return
        const now = held
        held = []
        for (const h of now) keeper.giveBack(h.key, h.text)
    }
    readonly property Connections ended: Connections {
        target: failed.thread
        function onEditingChanged() { if (!failed.thread.editing) Qt.callLater(failed.release) }
    }
}
