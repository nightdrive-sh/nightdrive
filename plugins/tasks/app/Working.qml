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
    function begin(w) { words = w; told = false; restart() }
    function end() {
        stop()
        // Its answer may show no toast of its own (nothing changed): the busy one mustn't stay
        if (told && toast.busy && toast.text === words) toast.hide()
        told = false
    }
    onTriggered: { told = true; toast.show(words, { busy: true }) }
}
