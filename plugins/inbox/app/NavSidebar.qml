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
    function step(d) { store.pickView(views[Math.max(0, Math.min(views.length - 1, current + d))].key) }

    Keys.onPressed: e => {
        const k = e.key
        root.c.moved(e)                  // j k and the arrows here show the picked row's frame too (AppLook)
        if (k === Qt.Key_Down || k === Qt.Key_J) step(1)
        else if (k === Qt.Key_Up || k === Qt.Key_K) step(-1)
        else if (k >= Qt.Key_1 && k < Qt.Key_1 + views.length
                 && !(e.modifiers & (Qt.ControlModifier | Qt.MetaModifier | Qt.AltModifier)))
            store.pickView(views[k - Qt.Key_1].key)              // 1–3 as in the messages, rather than nothing (#4435)
        else if (k === Qt.Key_Home) step(-views.length)
        else if (k === Qt.Key_End) step(views.length)
        else if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_Right].indexOf(k) >= 0
                 || e.text === "l" || e.text === "h") root.done()
        else return
        e.accepted = true
    }

    Flickable {
        id: flick
        TouchScroll { view: flick }
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentHeight: column.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        ColumnLayout {
            id: column
            width: flick.width
            spacing: 2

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

            Item { implicitHeight: 12 }
        }
    }
}
