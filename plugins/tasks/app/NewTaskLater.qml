import QtQuick
import qs.kit

// New task's question (NewTaskPrompt), made when first asked (#6050): until then it answers as one that isn't open.
Item {
    id: root
    required property QtObject c
    required property var edits
    required property var toast
    property string today: ""
    readonly property alias item: later.item
    readonly property bool shown: item ? item.shown : false
    readonly property var typed: item ? item.typed : null
    readonly property var taken: item ? item.taken : null
    readonly property Item card: item ? item.card : null
    signal closed()
    anchors.fill: parent
    function made() { return later.made() }
    function open(...args) { return made().open(...args) }
    function setDue(due) { made().setDue(due) }
    function insert(text) { made().insert(text) }
    function dropFiles(paths) { made().dropFiles(paths) }
    AppLater {
        id: later
        under: root
        file: Qt.resolvedUrl("NewTaskPrompt.qml")
        given: () => ({ c: root.c, edits: root.edits, toast: root.toast, today: Qt.binding(() => root.today) })
        onCame: item => item.closed.connect(root.closed)
    }
}
