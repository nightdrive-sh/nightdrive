import QtQuick
import qs.kit

// The place of a project's manager (PmPane) beside its tasks, which is made when the first project is shown with it: the
// window opens on Needs you or Today (#6050, as PageLater). Until then it answers as a pane with nothing written.
Item {
    id: root
    property alias given: later.given
    signal came(Item item)
    required property bool wanted           // it shows
    readonly property alias item: later.item
    AppLater {
        id: later
        under: root
        file: Qt.resolvedUrl("PmPane.qml")
        onCame: item => { item.anchors.fill = root; root.came(item) }
    }
    function made() { return later.made() }
    // A moment later: a task opened from elsewhere shows its project's list only on the way (openNumber)
    onWantedChanged: if (wanted) Qt.callLater(() => { if (wanted) made() })
    Component.onCompleted: if (wanted) made()

    readonly property string listId: item ? item.listId : ""
    readonly property var drafts: item ? item.drafts : ({})
    readonly property var sending: item ? item.sending : null       // its ClaudeOutbox
    readonly property var unsent: sending ? sending.unsent : null
    readonly property bool typing: item ? item.typing : false
    readonly property int cursor: item ? item.cursor : 0
    readonly property bool inUse: item ? item.inUse : false
    function keepDrafts(all) { if (item || Object.keys(all || {}).length) made().keepDrafts(all) }
    function addDrafts(saved) { made().addDrafts(saved) }
    function restoreSending(kept) { if (kept) made().sending.restore(kept) }

    function accountSet() { if (item) item.accountSet() }
    function letGo(scenePoint) { if (item) item.letGo(scenePoint) }
    function focusField() { made().focusField() }
    function focusForward() { made().focusForward() }
    function startKey() { made().startKey() }
    function threadToEnd() { made().threadToEnd() }
    function insertText(text) { made().insertText(text) }
    function takeFiles(paths) { return made().takeFiles(paths) }
}
