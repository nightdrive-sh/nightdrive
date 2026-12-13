import QtQuick
import QtQuick.Layouts
import qs.kit

// The sidebar: the rooms, each with how many of its lights are on, under the headings they are given (a room's `group`:
// neighbours with the same one share it), and New room at the foot. In a narrow window it takes the whole width while it
// shows (shell.qml's onePane), and picking a room shows its page.
AppSidebar {
    id: root
    required property QtObject store
    property string current: ""          // the room whose page shows
    property bool active: false          // the keys are in the sidebar
    signal picked(string id)
    signal newRoom()
    signal menuAsked(string id)
    title: "Home"
    // The logo as Tasks' and the others' (#3977): 19 px, its top 2 px over the page's line, the rows as there
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    FontMetrics { id: name17; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)

    Repeater {
        model: root.store.rooms
        delegate: ColumnLayout {
            id: entry
            required property var modelData
            required property int index
            readonly property string group: modelData.group || ""
            readonly property string before: index > 0 ? root.store.rooms[index - 1].group || "" : ""
            readonly property int on: root.store.onCount(modelData)
            Layout.fillWidth: true
            spacing: 0
            AppNavSection {
                visible: entry.group !== "" && entry.group !== entry.before
                c: root.c
                text: entry.group
            }
            // After a heading's rooms, one without a heading: a little apart, so it isn't taken for theirs
            Item { visible: entry.group === "" && entry.before !== ""; Layout.preferredHeight: 14 }
            AppNavRow {
                c: root.c
                glyph: entry.modelData.glyph || "house"
                label: entry.modelData.name
                count: entry.on ? String(entry.on) : ""
                countColor: root.c.dim
                selected: root.current === entry.modelData.id
                active: root.active
                onClicked: root.picked(entry.modelData.id)
                TapHandler { acceptedButtons: Qt.RightButton; onTapped: root.menuAsked(entry.modelData.id) }
            }
        }
    }
    Item { Layout.fillHeight: true }
    foot: AppNavRow { c: root.c; glyph: "plus"; label: "New room"; count: "⌘⇧N"; onClicked: root.newRoom() }
}
