import QtQuick
import QtQuick.Layouts
import qs.kit

// The sidebar: the rooms, each with how many of its lights are on, under the headings they are given (a room's `group`:
// neighbours with the same one share it), and New group at the foot. In a narrow window it takes the whole width while it
// shows (shell.qml's onePane), and picking a room shows its page. A room drags to another place (RoomDrop).
AppSidebar {
    id: root
    required property QtObject store
    property string current: ""          // the room whose page shows
    property bool active: false          // the keys are in the sidebar
    signal picked(string id)
    signal newRoom()
    signal menuAsked(string id)
    signal moved(string id, int to, string group)
    // A block dragged over the rooms (BlockDrag): the room at a point of the window, "" for none, and the one it would go to
    property string dropId: ""
    function roomAt(scenePos) {
        if (!visible || !overRows(scenePos)) return ""
        for (let i = 0; i < entries.count; i++) {
            const row = entries.itemAt(i) ? entries.itemAt(i).row : null
            if (row && row.contains(row.mapFromItem(null, scenePos.x, scenePos.y))) return entries.itemAt(i).modelData.id
        }
        return ""
    }
    title: "Home"
    property bool claudeButton: false    // one pane: the robot at the window's corner, as on the page
    signal claudeAsked()
    titleItems: AppIconButton {
        visible: root.claudeButton
        c: root.c; glyph: "bot"; glyphSize: 16; tip: "Arrange the pages with Claude"; keys: "⌘J"; tipAlign: "right"
        onClicked: root.claudeAsked()
    }
    // The logo as Tasks' and the others' (#3977): 19 px, its top 2 px over the page's line, the rows as there
    titleSize: 19
    titleY: c.top - (c.compact ? 0 : 2) - 2
    FontMetrics { id: name17; font.family: root.c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)

    // A room moved with ⌥↑ ⌥↓ (PageEdits.move) slides to its new place once the rooms are read again (#5162)
    readonly property ListSlide slide: ListSlide {
        rows: entries.parent
        key: item => item.modelData ? item.modelData.id : undefined
        part: item => item.row || item          // the room's row, not its group's heading over the first one
    }
    Connections {
        target: root.store
        function onRoomsChanged() { Qt.callLater(root.slide.play) }
        function onErrorChanged() { if (root.store.error) root.slide.forget() }    // the move failed: nothing to slide
    }

    Repeater {
        id: entries
        model: root.store.rooms
        delegate: ColumnLayout {
            id: entry
            required property var modelData
            required property int index
            readonly property string group: modelData.group || ""
            readonly property string before: index > 0 ? root.store.rooms[index - 1].group || "" : ""
            readonly property alias row: roomRow
            Layout.fillWidth: true
            spacing: 0
            AppNavSection {
                visible: entry.group !== "" && entry.group !== entry.before
                c: root.c
                text: entry.group
            }
            // After a heading's rooms, one without a heading: a little apart, so it isn't taken for theirs
            Item { visible: entry.group === "" && entry.before !== ""; Layout.preferredHeight: 14 }
            RoomRow {
                id: roomRow
                c: root.c
                room: entry.modelData
                on: root.store.onCount(entry.modelData)
                tint: root.store.tintOf(entry.modelData)
                drop: dropper
                dropTarget: root.dropId === entry.modelData.id
                selected: root.current === entry.modelData.id
                active: root.active
                onClicked: root.picked(entry.modelData.id)
                TapHandler { acceptedButtons: Qt.RightButton; onTapped: root.menuAsked(entry.modelData.id) }
            }
        }
    }
    Item { Layout.fillHeight: true }
    foot: AppNavRow { c: root.c; glyph: "plus"; label: "New group"; count: "⌘⇧N"; onClicked: root.newRoom() }

    RoomDrop {
        id: dropper
        parent: root                      // not the column's, which would lay it out as a row
        anchors.fill: parent
        c: root.c
        sidebar: root
        rooms: root.store.rooms
        rows: () => root.store.rooms.filter((r, i) => entries.itemAt(i)).map((r, i) => {
            const entry = entries.itemAt(i), top = entry.row.mapToItem(dropper, 0, 0).y
            return { id: r.id, group: r.group || "", head: entry.mapToItem(dropper, 0, 0).y, top: top, bottom: top + entry.row.height }
        })
        onMoved: (id, to, group) => root.moved(id, to, group)
    }
}
