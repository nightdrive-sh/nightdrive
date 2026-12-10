import QtQuick
import qs
import qs.kit

// Asks before what can't be undone (deleting for good, emptying Trash or Spam, deleting a folder: Actions.qml and
// SortMenus.qml set win.confirm { title, detail, action, run }): the kit's AppConfirm (#4968), its answers large pills
// with their keys as caps, the action strong with its glyph. Enter does it, Esc or a click outside doesn't. Apart from
// shell.qml, which shows it over the window.
AppConfirm {
    required property var win
    visible: win.confirm !== null
    c: win.look
    cardWidth: 520
    question: win.confirm ? win.confirm.title : ""
    detail: win.confirm ? win.confirm.detail : ""
    action: win.confirm ? win.confirm.action : ""
    glyph: "trash-2"        // every question here deletes something
    onAnswered: ok => {
        const run = win.confirm ? win.confirm.run : null
        win.confirm = null
        if (ok && run) run()
    }
}
