import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The review's views: Overview first, then each section there is (Store.shown), with how many each has; 1–9 pick
// them by place. From the keyboard (Tab, h or ←: shell.qml) j k pick, l ⏎ → Esc or Tab go back to the list.
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false
    signal done()
    signal chosen()                              // a click picked a view: a narrow window shows the list again
    title: "Today"

    readonly property var views: [{ key: "all", name: "Overview", glyph: "sunrise" }].concat(store.shown)
    readonly property int current: views.findIndex(v => v.key === store.view)
    function openAt(i) { if (i >= 0 && i < views.length) store.view = views[i].key }
    function step(d) { openAt(Math.max(0, Math.min(views.length - 1, (current < 0 ? 0 : current) + d))) }      // Ctrl ↑ ↓ from the list
    NavKeys { id: navKeys }

    Keys.onPressed: e => {
        root.c.moved(e)
        const i = navKeys.row(e, Math.max(0, current), views.length)
        if (i >= 0) openAt(i)
        else if (navKeys.leaves(e)) root.done()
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
