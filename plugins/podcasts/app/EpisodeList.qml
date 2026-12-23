import QtQuick
import Quickshell
import qs
import qs.kit

// A list of episodes: New episodes by day, Up Next (dragged by a row's grip), a podcast's page under its head. The rows
// are kept by their ids as they change, so the list stays where it is while one is heard or another comes.
ListView {
    id: root
    required property QtObject c
    required property var win
    property var rows: []                   // episodes; one with `head` has that heading over it (a day)
    property int index: -1
    property var keys: null                 // PodKeys: its marks
    property bool covers: true
    property bool active: false             // the keys are here
    property bool grips: false
    signal picked(int i)
    signal menuAsked(var episode, Item item, point at)

    TouchScroll { view: root }
    AppBlankTap { view: root; onBlank: root.keys.clearMarks() }
    clip: true
    spacing: 1
    bottomMargin: 20
    currentIndex: index
    highlightFollowsCurrentItem: false
    model: ScriptModel { values: root.rows; objectProp: "id" }
    onIndexChanged: if (index >= 0) positionViewAtIndex(index, ListView.Contain)

    // Where a row dragged by its grip would land, by the pointer over the rows
    property int dragged: -1
    property int target: -1
    function over(sceneY) {
        const y = contentItem.mapFromItem(null, 0, sceneY).y
        const i = indexAt(width / 2, y)
        if (i >= 0) target = i
        else if (y < 0) target = 0
        else if (y > contentHeight - 1) target = count - 1
        if (sceneY < mapToItem(null, 0, 0).y + 30) contentY = Math.max(originY, contentY - 8)
        else if (sceneY > mapToItem(null, 0, height).y - 30) contentY = Math.min(Math.max(originY, originY + contentHeight - height), contentY + 8)
    }

    delegate: Item {
        id: cell
        required property var modelData
        required property int index
        width: ListView.view.width
        height: (day.visible ? day.height : 0) + row.height
        Text {
            id: day
            visible: !!cell.modelData.head
            height: cell.index === 0 ? 30 : 48
            x: root.c.rowPad
            verticalAlignment: Text.AlignBottom
            bottomPadding: 6
            textFormat: Text.PlainText
            text: cell.modelData.head || ""
            font.family: root.c.font; font.pixelSize: Theme.size.body; font.weight: Theme.weight.demibold
            color: root.c.dim
        }
        EpisodeRow {
            id: row
            y: day.visible ? day.height : 0
            width: cell.width
            c: root.c; win: root.win
            episode: cell.modelData
            cover: root.covers
            grip: root.grips
            selected: root.index === cell.index
            checked: root.keys.isMarked(cell.modelData)
            active: root.active
            opacity: root.dragged === cell.index ? 0.45 : 1
            onOpened: { root.picked(cell.index); root.win.openRow(cell.modelData) }
            onMenuAsked: (item, at) => { root.picked(cell.index); root.menuAsked(cell.modelData, item, at) }
            onGripped: y => { root.dragged = cell.index; root.over(y) }
            onDropped: {
                const from = root.dragged, to = root.target
                root.dragged = root.target = -1
                if (from >= 0 && to >= 0 && to !== from) root.win.acts.move(cell.modelData, to + 1)
            }
            // Where it would land
            Rectangle {
                visible: root.dragged >= 0 && root.target === cell.index && root.target !== root.dragged
                anchors.left: parent.left; anchors.right: parent.right
                y: root.target > root.dragged ? parent.height - 1 : -1
                height: 2; radius: 1
                color: root.c.primary
            }
        }
    }
}
