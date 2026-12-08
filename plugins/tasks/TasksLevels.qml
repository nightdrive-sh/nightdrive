import QtQuick
import Quickshell
import qs

// Tasks' part of the launcher (plugin-parts lists it while the plugin is on): Add task at the root under Ask Claude,
// found by the root search too, which closes the launcher and opens New task (NewTaskDialog.qml, as Hyper Space does). Adding a task was
// the launcher's own Tasks page until #4088; it now has a window of its own, so it has no levels here. Launcher.qml asks
// it like its own level files.
Item {
    id: t
    property var launcher: null               // Launcher.qml sets it once the file is loaded

    // keyHint: its key on the row, found by the row's name in SHORTCUTS.md ("Add task: …")
    readonly property var firstItems: [{ kind: "taskadd", name: "Add task", glyph: "plus", keyHint: true,
                                         extra: "tasks new task todo to-do reminder" }]
    readonly property var levels: []
    readonly property var titles: ({})
    readonly property var parents: ({})

    function footer(level) { return "" }
    function opened() {}
    function entered(level) {}
    function items(level, q) { return [] }
    function activate(it) {
        if (it.kind !== "taskadd") return false
        launcher.open = false
        Quickshell.execDetached(["qs", "ipc", "call", "newTask", "open"])
        return true
    }
    function shiftActivate(it) {}
}
