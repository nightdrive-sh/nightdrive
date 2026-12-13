import QtQuick
import QtQuick.Layouts
import qs.kit

// The sidebar: the rooms, each with how many of its lights are on, and New room at the foot. In a narrow window it
// takes the whole width while it shows (shell.qml's onePane), and picking a room shows its page.
AppSidebar {
    id: root
    required property QtObject store
    property string current: ""          // the room whose page shows
    property bool active: false          // the keys are in the sidebar
    signal picked(string id)
    signal newRoom()
    title: "Home"
    // The logo as Tasks' and the others' (#3977): 19 px, its top 2 px over the page's line, the rows as there
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    FontMetrics { id: name17; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)

    Repeater {
        model: root.store.rooms
        delegate: AppNavRow {
            required property var modelData
            readonly property int on: root.store.onCount(modelData)
            c: root.c
            glyph: modelData.glyph || "house"
            label: modelData.name
            count: on ? String(on) : ""
            countColor: root.c.dim
            selected: root.current === modelData.id
            active: root.active
            onClicked: root.picked(modelData.id)
        }
    }
    Item { Layout.fillHeight: true }
    foot: AppNavRow { c: root.c; glyph: "plus"; label: "New room"; count: "⌘⇧N"; onClicked: root.newRoom() }
}
