import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The review's views: the whole day first, then each section there is (Store.shown), with how many each has; 1–9 pick
// them by place. From the keyboard (Tab, h or ←: shell.qml) j k pick, l ⏎ → Esc or Tab go back to the list.
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false
    signal done()
    signal chosen()                              // a click picked a view: a narrow window shows the list again
    title: "Today"

    readonly property var views: [{ key: "all", name: "The whole day", glyph: "sunrise" }].concat(store.shown)
    readonly property int current: views.findIndex(v => v.key === store.view)
    function openAt(i) { if (i >= 0 && i < views.length) store.view = views[i].key }
    function step(d) { openAt(Math.max(0, Math.min(views.length - 1, (current < 0 ? 0 : current) + d))) }

    Keys.onPressed: e => {
        const k = e.key
        root.c.moved(e)
        if (k === Qt.Key_Down || k === Qt.Key_J) step(1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) step(-1)
        else if (k === Qt.Key_Home) openAt(0)
        else if (k === Qt.Key_End) openAt(views.length - 1)
        else if (k >= Qt.Key_1 && k <= Qt.Key_9) openAt(k - Qt.Key_1)
        else if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Right].indexOf(k) >= 0
                 || e.text === "l" || e.text === "h") root.done()
        else return
        e.accepted = true
    }

    Repeater {
        model: root.views
        delegate: AppNavRow {
            required property var modelData
            Layout.fillWidth: true
            c: root.c
            // modelData may be gone for a moment while the views change (a source's section comes or goes)
            readonly property string key: modelData ? modelData.key : ""
            glyph: modelData ? modelData.glyph : ""
            label: modelData ? modelData.name : ""
            count: key === "all" || !key ? "" : String(root.store.count(key) || "")
            selected: root.store.view === key
            active: root.active
            onClicked: { root.store.view = key; root.chosen() }
        }
    }
    Item { Layout.fillHeight: true }
}
