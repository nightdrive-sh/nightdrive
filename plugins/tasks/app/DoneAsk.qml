import QtQuick
import qs.kit

// The user's Done on a task with open tasks inside it asks first (#4084): Done marks them done too (`tasks done
// --with-inner`), as a done task's inner ones would be left open where no view shows them. One Undo puts them all back.
// ask(question, detail, then): then() runs on the answer yes; Esc, Cancel or a click outside do nothing.
AppConfirm {
    id: root
    property var then: null
    visible: false
    action: "Mark all done"
    glyph: "circle-check"
    function ask(q, d, f) { question = q; detail = d; then = f; visible = true }
    onAnswered: ok => {
        visible = false
        const f = then
        then = null
        if (ok && f) f()
    }
}
