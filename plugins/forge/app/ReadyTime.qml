import QtQuick
import qs
import qs.kit
import "Times.js" as Times

// When the print is ready, in ReadyPanel (#4584): begun now, or at a time of the user's, for which it begins later by itself.
// A finish in the quiet hours (the settings') offers their end. `ready` is the time it goes by, 0 when it begins now.
Column {
    id: root
    required property QtObject c
    required property var store
    required property real seconds              // what it takes, 0 when it isn't known
    property string mode: "auto"                // "now": the offer was turned down; "at": a time typed in the field
    readonly property bool known: seconds > 0
    readonly property real finish: Regional.now.getTime() + seconds * 1000      // begun now; follows the clock
    readonly property real morning: known ? Times.morning(finish, store.printer.quiet || null) : 0
    readonly property string typed: Regional.parseTime(field.text)
    readonly property real ready: !known ? 0 : mode === "auto" ? morning : mode === "at" && typed ? Times.nextAt(finish, typed) : 0
    readonly property real start: ready - seconds * 1000
    readonly property bool valid: mode !== "at" || typed !== ""
    signal accepted()
    signal leaving()                             // the keys go back to the panel
    spacing: 10

    function back() { mode = "auto"; leaving() }
    function reset() { mode = "auto"; field.text = "" }
    function choose() {
        if (!known) return
        field.text = Regional.format(new Date(ready || finish), "time")
        mode = "at"
        field.input.forceActiveFocus()
        field.input.selectAll()
    }

    Text {
        width: parent.width; wrapMode: Text.Wrap
        text: !root.known ? "Working out when it is ready…"
            : root.mode === "at" ? (!root.valid ? "Type a time, as 7 or 7:30."
                                  : "Starts " + root.store.when(root.start) + ", ready " + root.store.when(root.ready) + ".")
            : root.ready ? "Finishes " + root.store.when(root.finish) + ". Start at " + root.store.when(root.start) + ", so it is ready at " + root.store.when(root.ready) + "?"
            : "Finishes " + root.store.when(root.finish) + "."
        font.family: root.c.font; font.pixelSize: Theme.size.text; font.features: { "tnum": 1 }
        color: !root.valid ? root.c.danger : root.known ? root.c.title : root.c.dim
    }
    AppField {
        id: field
        visible: root.mode === "at"
        width: 220
        c: root.c
        label: "Ready at"; hint: "7, 7:30"
        onAccepted: root.accepted()
        onEscaped: root.back()
    }
}
