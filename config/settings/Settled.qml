import QtQuick
import Quickshell

// A dragged or stepped value whose saving starts a program: shown at once, saved once it has held still, so the saves
// don't overtake one another
Scope {
    id: s
    property real from: 0                   // the saved value
    property real pending: -1
    readonly property real value: pending >= 0 ? pending : from
    signal save(real v)
    function set(v) { pending = v; wait.restart() }
    function done() {
        if (pending < 0) return
        const v = pending
        save(v)                             // from follows at once
        pending = -1
    }
    Timer { id: wait; interval: 250; onTriggered: s.done() }
    Component.onDestruction: done()
}
