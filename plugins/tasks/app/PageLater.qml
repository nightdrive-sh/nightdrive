import QtQuick
import qs.kit

// The main window's place for a task's page (OpenPage), which is made when the first task is opened: the window opens on a
// list, and the page with its note and conversation was a good part of what its start took (#6050). Until then this answers
// as a page with nothing open, so the rest of the window asks it the same either way. The page stays once made.
Item {
    id: root
    property alias given: later.given
    signal came(Item item)
    required property bool wanted           // a task is open
    readonly property alias item: later.item
    AppLater {
        id: later
        under: root
        file: Qt.resolvedUrl("OpenPage.qml")
        onCame: item => { item.anchors.fill = root; root.came(item) }
    }
    function made() { return later.made() }
    onWantedChanged: if (wanted) made()
    Component.onCompleted: if (wanted) made()

    readonly property bool writing: item ? item.writing : false
    readonly property bool messaging: item ? item.messaging : false
    readonly property bool dragging: item ? item.dragging : false
    readonly property Item dueItem: item ? item.dueItem : null
    readonly property Item kindItem: item ? item.kindItem : null
    readonly property Item askItem: item ? item.askItem : null
    readonly property Item tryAnchor: item ? item.tryAnchor : null
    readonly property Item accountAnchor: item ? item.accountAnchor : null
    // ViewKeep's: what is written there, and where
    readonly property int pane: item ? item.pane : 0
    readonly property var drafts: item ? item.drafts : ({ messages: {}, notes: {} })
    readonly property var field: item ? item.field : null
    readonly property var unsaved: item ? item.unsaved : null
    function keepDrafts(k) { if (item || Object.keys((k || {}).messages || {}).length || Object.keys((k || {}).notes || {}).length) made().keepDrafts(k) }
    function addDrafts(k) { made().addDrafts(k) }
    function resumeField(f) { if (item) item.resumeField(f) }

    function flush() { if (item) item.noteWrite.flush() }
    function letGo(scenePoint) { if (item) item.letGo(scenePoint) }
    // The keys' (PageKeys, TaskKeys): a task is open, so the page is there
    function editNote() { made().editNote() }
    function toggleNote() { made().toggleNote() }
    function swapPane() { made().swapPane() }
    function focusMessage() { made().focusMessage() }
    function focusForward() { made().focusForward() }
    function editQueued() { return made().editQueued() }
    function turnClaude() { return made().turnClaude() }
    function threadToEnd() { made().threadToEnd() }
    function amongInner(did) { return made().amongInner(did) }
    function step(d) { return made().step(d) }
    function pasteFiles() { return made().pasteFiles() }
    function dropFiles(paths) { return made().dropFiles(paths) }
}
