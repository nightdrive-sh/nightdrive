pragma Singleton
import QtQuick
import Quickshell

// The drags out of this app's windows that are under way (AppDragOut puts itself here), so that a window closed in the
// middle of one doesn't end it (#6348). On Wayland a drag is its program's: with the program gone the file vanishes from
// the pointer. And Qt runs it in a loop inside the pressed row's own handler, so the row's window has to outlive it too.
// A closed window is out of sight at once all the same; only what would destroy it or quit goes through after().
Singleton {
    id: root
    property var drags: []
    readonly property bool on: drags.length > 0
    property var waiting: []

    // then() at once without a drag, else when the last one is over: dropped and its data read, or cancelled
    function after(then) { if (on) waiting = waiting.concat([then]); else then() }

    function began(d) { if (drags.indexOf(d) < 0) drags = drags.concat([d]) }
    function ended(d) {
        if (drags.indexOf(d) < 0) return
        drags = drags.filter(x => x !== d)
        if (!on) Qt.callLater(root.over)      // out of the handler the drag ran in first
    }
    function over() {
        if (on) return                        // another began meanwhile
        const all = waiting
        waiting = []
        for (const then of all) then()
    }
}
