import QtQuick
import qs
import QtQuick.Layouts
import qs.kit

// The sidebar: Inbox, Unread and Archive. From the keyboard (Tab, h or ←: shell.qml): ↑ ↓ (j k) and 1–3 pick, l ⏎ → Esc or Tab
// back to the messages, as Tasks' sidebar; the picked row's frame shows the keys are here.
AppSidebar {
    id: root
    required property QtObject store
    property bool active: false          // the keyboard is here: the picked row has the kit's frame
    signal done()                        // back to the messages (the keyboard's)
    signal chosen()                      // a click picked a row: a narrow window shows the list again
    title: "Inbox"

    readonly property var views: [
        { key: "inbox", glyph: "mailbox", label: "Inbox" },
        { key: "unread", glyph: "mail", label: "Unread" },
        { key: "archive", glyph: "archive", label: "Archive" }
    ]
    // Every row in order, for the keys
    readonly property int current: views.findIndex(v => v.key === store.view)
    NavKeys { id: navKeys }

    Keys.onPressed: e => {
        root.c.moved(e)                  // j k and the arrows here show the picked row's frame too (AppLook)
        const i = navKeys.row(e, current, views.length)
        if (i >= 0) store.pickView(views[i].key)
        else if (navKeys.leaves(e)) root.done()
        else return
        e.accepted = true
    }

    Repeater {
        model: root.views
        delegate: AppNavRow {
            required property var modelData
            required property int index
            c: root.c
            glyph: modelData.glyph; label: modelData.label
            // The inbox's unread count by Inbox and Unread; the archive has none to count
            count: modelData.key !== "archive" && root.store.unread ? String(root.store.unread) : ""
            countColor: root.c.primary
            selected: root.current === index
            active: root.active
            onClicked: { root.store.pickView(modelData.key); root.chosen() }
        }
    }
    Item { Layout.fillHeight: true }
}
