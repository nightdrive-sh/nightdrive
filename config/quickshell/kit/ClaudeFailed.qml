import QtQuick

// What failed after it left a ClaudeThread, as its ClaudeOutbox (target) tells (#4773): a changed queued message's new
// words, which the field had been emptied of, come back to it (being changed again while the old ones still wait in
// the queue), or to the draft of the thread they were for when another shows; a failed answer lets the question card's
// Allow and Deny work again, as the same ask stays and only a new one would.
Connections {
    required property var thread
    required property var field
    required property var keeper        // ClaudeDrafts
    required property var card          // ClaudePermit
    ignoreUnknownSignals: true

    function onEditFailed(key, old, text) {
        if (!text) return                   // taking it away failed: it stays queued, nothing lost
        if (key === thread.where && !thread.editing && field.text.trim() === "" && thread.queuedAt(old, -1) >= 0) {
            field.text = text
            field.cursorPosition = field.length
            thread.editing = old
        }
        else keeper.giveBack(key, text)
    }
    function onAnswerFailed(key) { if (key === thread.where) card.failed() }
}
