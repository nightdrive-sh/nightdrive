import QtQuick

// The front page's and the list's keys (Front.qml); what they don't take goes on to the window's (windowKey). KeyHelp.qml
// has a line for each.
QtObject {
    required property var app        // the window
    required property var front      // Front
    property bool gPending: false
    readonly property Timer gTimer: Timer { interval: 800; onTriggered: gPending = false }

    function press(e) {
        const k = e.key, shift = e.modifiers & Qt.ShiftModifier
        const gg = gPending && e.text === "g"
        gPending = false
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) {
            if (k !== Qt.Key_Backspace) { app.windowKey(e); return }
            if (!e.isAutoRepeat) app.askRemove(app.source)
            e.accepted = true
            return
        }
        app.look.moved(e)
        const cur = app.stories[front.current]
        // ⇧F ⇧L: the front page or the list (as Calendar's ⇧D ⇧W pick its view)
        if (shift && k === Qt.Key_F) app.setting("layout", "front")
        else if (shift && k === Qt.Key_L) app.setting("layout", "list")
        // PgUp PgDn and Space turn the page (in the list, a screenful); the arrows and h j k l move the keyboard's
        // story by where it is on the page, on to the next page at its edge (#5400). In the list → l bring
        // the keys to the story beside it (narrower, open it)
        else if (k === Qt.Key_PageDown || (k === Qt.Key_Space && !shift)) front.turn(1)
        else if (k === Qt.Key_PageUp || (k === Qt.Key_Space && shift)) front.turn(-1)
        else if (front.listMode && (k === Qt.Key_Right || k === Qt.Key_L)) front.enter()
        else if (k === Qt.Key_Right || k === Qt.Key_L) front.move("right")
        // From the left edge of the first page, or the list, on to the sidebar; a held one stops there
        else if (k === Qt.Key_Left || k === Qt.Key_H) { if (!front.move("left") && !e.isAutoRepeat) app.toSide() }
        else if (k === Qt.Key_Down || k === Qt.Key_J) front.move("down")
        else if (k === Qt.Key_Up || k === Qt.Key_K) front.move("up")
        else if (k === Qt.Key_Home || gg) front.first()
        else if (k === Qt.Key_End || e.text === "G") front.last()
        else if (e.text === "g") { gPending = true; gTimer.restart() }
        else if (k === Qt.Key_Return || k === Qt.Key_Enter) app.open(front.current)
        else if (k === Qt.Key_S) app.toggleSaved(cur)
        else if (k === Qt.Key_A) app.toggleLater(cur)
        else if (k === Qt.Key_O) app.openLink(cur)
        else if (k === Qt.Key_D || k === Qt.Key_Delete) app.askRemove(app.source)
        else if (k === Qt.Key_R || k === Qt.Key_F2) app.askRename(app.source)
        else if (k === Qt.Key_Escape && app.fromFeeds) app.openFeeds()
        else { app.windowKey(e); return }
        e.accepted = true
    }
}
