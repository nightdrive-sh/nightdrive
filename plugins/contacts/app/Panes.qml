import QtQuick
import qs.kit

// Tab and ⇧Tab move the keys between the sidebar and the list or the open card, as in every app (#5667); ⏎ l o → take
// them on from the list to the card, and Esc h ← back. The list keeps the keys for the sidebar too (`pane` says which they
// act on: there ↑ ↓ pick a row); the card takes them itself, a line of it at a time (ContactCard's line), so a number or
// an address can be copied without the mouse. gg ⇧G go to the first and last contact, as the apps share them (#4097).
QtObject {
    id: root
    required property var win
    required property Item list
    required property Item card
    property string pane: "list"
    // g starts a pair (gg: the first contact); a lone g is forgotten after a moment
    property bool gPending: false
    readonly property Timer gTimer: Timer { interval: 800; onTriggered: root.gPending = false }
    readonly property NavKeys navKeys: NavKeys {}
    // The sidebar hides in a narrow window, and the keys go back to the list with it
    readonly property string at: pane === "sources" && win.sidebarShown ? "sources" : "list"

    function toList() { pane = "list"; list.forceActiveFocus() }
    function toSources() { if (win.sidebarShown) { pane = "sources"; list.forceActiveFocus() } else toList() }
    function toCard() {
        if (!win.contact) return false
        if (win.onePane) win.openCard(); else card.forceActiveFocus()
        card.line = 0
        return true
    }

    // From the list's key handler, before its own keys: true when the key was Tab's or the sidebar's
    function pressed(e) {
        const k = e.key, t = e.text
        const plain = (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)) === 0
        const g = gPending
        gPending = false; gTimer.stop()
        if (at !== "sources") {
            if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { toSources(); return true }
            return plain && listKey(k, t, g)
        }
        const i = navKeys.row(e, win.source, win.sources.length)
        // The first g of gg stays on the row: picked again, its list would start from the top
        if (i >= 0) { if (i !== win.source) win.pickSource(i, true) }
        else if (navKeys.leaves(e)) pane = "list"
        // The contact beside the sidebar isn't what the keys are on: d asked to delete it (#5667)
        else if (k === Qt.Key_Delete || k === Qt.Key_Backspace || plain && (t === "d" || t === "e" || t === "w")) {}
        else return false
        return true
    }

    // The list's keys that are about where it is: h ← out to the sidebar (none in a narrow window, where it hides),
    // gg the first contact, ⇧G the last (Home End do the same in the list's handler)
    function listKey(k, t, g) {
        if (k === Qt.Key_Left || t === "h") { if (win.sidebarShown) pane = "sources" }
        else if (t === "g" && g) win.move(-win.shown.length)
        else if (t === "g") { gPending = true; gTimer.restart() }
        else if (t === "G") win.move(win.shown.length)
        else return false
        return true
    }

    // The card's Tab: to the sidebar (the list, when it hides); in one pane, where the card is alone, out of its lines
    function fromCard() {
        if (win.onePane) card.line = -1
        else toSources()
    }
}
