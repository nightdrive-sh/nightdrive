import QtQuick
import qs
import qs.kit

// A question before what can't be undone (removing a feed): the kit's AppConfirm (Return does it, Esc or a click
// outside doesn't), with Reader's ask(): it shows it and takes the keys; the window gets them back from closed().
AppConfirm {
    id: root
    property var onYes: null
    signal closed()
    visible: false

    function ask(title, text, action, yes) {
        question = title; detail = text; root.action = action; onYes = yes
        visible = true
    }
    onAnswered: ok => {
        visible = false
        const f = onYes
        onYes = null
        closed()
        if (ok && f) f()
    }
}
