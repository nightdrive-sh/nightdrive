import QtQuick

// A change on many tasks that takes a while (#4940): past `after` ms the toast says what is at work ("Moving 30
// tasks…") with a turning glyph (AppToast's busy), until its answer's own toast replaces it. One quick enough shows
// nothing more than its answer. begin() before the command, end() once it has answered.
Timer {
    id: root
    required property var toast
    interval: 500
    property string words: ""
    property bool told: false
    property int turn: 0
    // Answers its turn, for end(): a second change begun before the first answered is the toast's now, and the first's
    // end mustn't take it away
    function begin(w) { words = w; told = false; restart(); return ++turn }
    function end(mine) {
        if (mine !== turn) return
        stop()
        // Its answer may show no toast of its own (nothing changed): the busy one mustn't stay
        if (told && toast.busy && toast.text === words) toast.hide()
        told = false
    }
    onTriggered: { told = true; toast.show(words, { busy: true }) }
}
