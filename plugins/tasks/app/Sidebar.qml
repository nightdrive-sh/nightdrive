import QtQuick
import QtQuick.Layouts
import qs
import qs.kit

// The sidebar: the app's name, Needs you, Running (#3899) and Today, the projects under their heading, and Done at the foot
// (Status.sources). A click picks one; ⌃↑ ⌃↓ and 1–9 do it from the keys (shell.qml). The + by PROJECTS makes a new
// one, a right click on a project offers its menu (ListEdits: Rename, Delete). The kit's sidebar, whose look came from
// here (#3885): the name level with the page's heading (TaskList), the rows a little further under it.
AppSidebar {
    id: side
    property var sources: []
    property int current: 0
    property bool active: false       // the keys are in the sidebar (Tab): the picked row has the kit's frame (AppNavRow)
    property int dropIndex: -1        // a project a dragged task would go to (TaskDrag): AppNavRow's dropTarget look
    // The row under a point of the window, if take(index) says it would take the drop; else -1
    function dropAt(scenePos, take) {
        if (!visible) return -1
        for (let i = 0; i < repeater.count; i++) {
            const box = repeater.itemAt(i) ? repeater.itemAt(i).box : null
            if (!box) continue
            const p = box.mapFromItem(null, scenePos.x, scenePos.y)
            if (p.x >= 0 && p.y >= 0 && p.x < box.width && p.y < box.height) return take(i) ? i : -1
        }
        return -1
    }
    signal picked(int index)
    signal newList()
    signal menu(int index, Item anchor)

    title: "Tasks"
    titleY: c.top - (c.compact ? 0 : 2)     // a big window: 2 px higher (Jari)
    contentTop: titleBottom + (c.compact ? 18 : 28)
    bottomMargin: 0

    Repeater {
        id: repeater
        model: side.sources
        delegate: ColumnLayout {
            id: entry
            required property var modelData
            required property int index
            readonly property Item box: row
            readonly property bool picked: index === side.current
            Layout.fillWidth: true
            spacing: 0
            // The projects' heading before the first list, and a gap before Done
            AppNavSection {
                visible: entry.modelData.kind === "list" && (entry.index === 0 || side.sources[entry.index - 1].kind !== "list")
                c: side.c
                text: "Projects"
                glyph: "plus"; tip: "New project"; keys: "⇧N"
                onClicked: side.newList()
            }
            Item { implicitHeight: entry.modelData.kind === "done" ? (side.c.compact ? 12 : 18) : 0 }
            AppNavRow {
                id: row
                c: side.c
                glyph: entry.modelData.glyph
                label: entry.modelData.name
                count: entry.modelData.count === 0 ? "" : entry.modelData.count
                countColor: entry.modelData.kind === "needs" ? side.c.primary : side.c.faint
                // A project's own colour (#3882), picked or not: it tells the projects apart at a glance
                glyphColor: entry.modelData.tint ? entry.modelData.tint
                          : entry.modelData.kind === "needs" && entry.modelData.count > 0 ? side.c.primary
                          : entry.picked ? side.c.accent : side.c.dim
                selected: entry.picked
                active: side.active
                dropTarget: entry.index === side.dropIndex
                onClicked: side.picked(entry.index)
                TapHandler {
                    acceptedButtons: Qt.RightButton
                    enabled: entry.modelData.kind === "list"
                    onTapped: side.menu(entry.index, row)
                }
            }
        }
    }
    Item { Layout.fillHeight: true }
}
