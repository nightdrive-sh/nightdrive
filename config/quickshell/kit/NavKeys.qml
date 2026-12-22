import QtQuick

// The shared keys (SharedKeys.js) in a sidebar's own Keys.onPressed, the same in every app (#5667): the sidebars each had
// the ones their author thought of, and j k worked where gg ⇧G or o did nothing. row(e, current, count) is the row the
// key goes to (↑ ↓ j k, Ctrl ↑ ↓, gg ⇧G Home End, 1–9), or -1 when it is no such key; leaves(e) says the keys go back to the list
// or page (l o ⏎ →, h ← Esc, Tab ⇧Tab). What is neither is the window's (?, /): leave it unaccepted, and it goes up to the
// item around the sidebar and the list.
QtObject {
    id: root
    property bool pending: false        // a g, waiting for its second
    readonly property Timer wait: Timer { interval: 800; onTriggered: root.pending = false }

    function plain(e) { return !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) }
    function row(e, current, count) {
        const k = e.key, gg = pending && e.text === "g"
        pending = false
        const step = k === Qt.Key_Down ? 1 : k === Qt.Key_Up ? -1 : 0     // with Ctrl or ⌘ too, as from the list
        if (!count || !plain(e) && (!step || e.modifiers & Qt.AltModifier)) return -1
        if (step > 0 || k === Qt.Key_J) return Math.min(count - 1, current + 1)
        if (step < 0 || k === Qt.Key_K) return Math.max(0, current - 1)
        if (k === Qt.Key_Home || gg) return 0
        if (k === Qt.Key_End || e.text === "G") return count - 1
        if (e.text === "g") { pending = true; wait.restart(); return current }
        if (k >= Qt.Key_1 && k <= Qt.Key_9) return k - Qt.Key_1 < count ? k - Qt.Key_1 : current
        return -1
    }
    function leaves(e) {
        return plain(e) && ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Right, Qt.Key_Left].indexOf(e.key) >= 0
                            || e.text === "l" || e.text === "o" || e.text === "h")
    }
}
