import QtQuick
import Quickshell

// Which tasks have their inner tasks open under them in Today and Upcoming (#4120, Status.nest): a click on a row's
// count (0/8) or Space on the picked row opens or closes it. Kept by task id for the window's life (and over a QML
// reload), so it stays as left when the view changes and back.
Item {
    id: fold
    required property var app           // shell.qml's window: shown, current, keys
    // Read from what is kept, not copied from it once: a reload puts the kept value back after the copy was made
    readonly property var open: { try { return JSON.parse(kept.open) || {} } catch (e) { return {} } }

    PersistentProperties {
        id: kept
        reloadableId: "tasksInnerFold"
        property string open: "{}"
    }

    // Only a row with view's tasks under it opens; the picked row stays picked, and one closed away gives its place to
    // the task it was in
    function toggle(task) {
        if (!task || !(task.nested > 0)) return
        const picked = app.keys ? app.shown[app.current] : null
        const next = Object.assign({}, open)
        if (next[task.id]) delete next[task.id]; else next[task.id] = true
        kept.open = JSON.stringify(next)
        if (!picked) return
        let i = app.shown.findIndex(t => t.id === picked.id)
        if (i < 0) i = app.shown.findIndex(t => t.id === task.id)
        if (i >= 0) app.current = i
    }
}
