import QtQuick
import qs.kit

// Tab and ⇧Tab move the keys between the view (month, week, day, agenda) and the sidebar's calendars, as in every app
// (#5667). The view keeps the focus for both: pane says which the keys act on. A sidebar that hides gives them back.
QtObject {
    id: root
    required property var win
    property string pane: "view"
    readonly property bool inSidebar: pane === "sidebar" && win.sidebarShown && !win.claudeCovers && !win.searching
    readonly property NavKeys navKeys: NavKeys {}

    // From the view's key handler, before its own keys: true when the key was Tab's or the sidebar's. The rest (n, t, / …)
    // act from the sidebar as in the view
    function pressed(e) {
        if (!inSidebar) {
            if (e.key !== Qt.Key_Tab && e.key !== Qt.Key_Backtab) return false
            if (win.sidebarShown) pane = "sidebar"      // hidden, there is nowhere to go
            return true
        }
        const i = navKeys.row(e, win.source, win.sources.length)
        if (i >= 0) win.pickSource(i)
        else if (navKeys.leaves(e)) pane = "view"
        else return false
        return true
    }
}
