import QtQuick
import QtQuick.Layouts
import qs
import qs.kit
import "Status.js" as Status

// The sidebar: the app's name, Needs you, Running (#3899) and Today, the projects under their heading, and Done last
// (Status.sources). A click picks one; ⌃↑ ⌃↓ and 1–9 do it from the keys (shell.qml). The + by PROJECTS makes a new
// one, a right click on a project offers its menu (ProjectMenu). The kit's sidebar, whose look came from
// here (#3885): the name level with the page's heading (TaskList), the rows a little further under it.
// With many projects the pinned ones come first and the rest fold under More (#3908, Status.projectRows, ProjectPins), a
// heading of its own that a click opens or closes (#4135). Both are in the user's order, which a drag changes; one dragged
// over the heading is pinned or unpinned (#4817, Status.dropPlace).
AppSidebar {
    id: side
    property var sources: []
    property int current: 0
    property bool active: false       // the keys are in the sidebar (Tab): the picked row has the kit's frame (AppNavRow)
    property int dropIndex: -1        // a project a dragged task would go to (TaskDrag): AppNavRow's dropTarget look
    property var pins: null           // ProjectPins: moveTo
    // A project dragged to another place: the row it goes before (or after, the last), where a line shows
    property int pinFrom: -1
    property int pinTo: -1
    property var pinRows: null        // the rows it began in
    readonly property bool dragging: pinFrom >= 0
    // Replaced, the dragged row is gone, and Qt may or may not say the drag ended: it ends here, with nothing moved (#4766)
    onSourcesChanged: {
        if (dragging && sources !== pinRows) pinCancel()
        Qt.callLater(rowSlide.play)          // a project moved with ⌥↑ ⌥↓ slides to its new place (#5162)
    }
    // ProjectPins.step remembers the rows before its command; the read after it brings them moved
    ListSlide {
        id: rowSlide
        rows: repeater.parent
        key: item => item.modelData ? item.modelData.kind + ":" + (item.modelData.id || "") : undefined
        part: item => item.box || item          // the row, not the Projects heading over the first one
    }
    readonly property var slide: rowSlide
    function pinCancel() { pinFrom = -1; pinTo = -1; pinRows = null }
    property bool pinAfter: false
    property point pinPoint
    onScrolledToChanged: if (dragging) pinOver(pinPoint)        // the wheel moved the rows under the drag
    function pinOver(pointer) {
        pinPoint = pointer
        const scenePos = clampToRows(pointer)       // never a place among rows scrolled out of sight
        let last = -1
        for (let i = 0; i < repeater.count; i++) {
            const s = sources[i], box = repeater.itemAt(i) ? repeater.itemAt(i).box : null
            if (!box || s.kind !== "more" && (s.kind !== "list" || s.archived)) continue
            const p = box.mapFromItem(null, scenePos.x, scenePos.y)
            if (p.y < box.height / 2) { pinTo = i; pinAfter = false; return }
            last = i
        }
        pinTo = last; pinAfter = true
    }
    function pinDrop() {
        const f = pinFrom, t = pinTo, same = sources === pinRows
        pinCancel()
        if (f < 0 || t < 0 || !same || !pins) return
        const to = Status.dropPlace(sources, f, t, pinAfter)
        if (to) pins.moveTo(sources[f], to)
    }
    // The row under a point of the window, if take(index) says it would take the drop; else -1
    function dropAt(scenePos, take) {
        if (!visible || !overRows(scenePos)) return -1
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
    // Row i's menu, as a right click on it (TasksIpc projectMenu)
    function openMenu(i) { const e = repeater.itemAt(i); if (e) menu(i, e.box) }
    signal settings()
    // Narrow, in the list's place (shell.qml sideOnly, #4191): a button at the title's right takes it away again
    property bool alone: false
    signal hide()

    title: "Tasks"
    // The logo this much higher (Jari tried 4, #3977), and a big window 2 px higher still; the rows stay where
    // they were (logoLift added back), so only the logo moves
    readonly property int logoLift: 2
    titleSize: 19       // 2 px over the kit's 17 (Jari, #3977); the rows stay where they were at 17 (name17)
    titleY: c.top - (c.compact ? 0 : 2) - logoLift
    FontMetrics { id: name17; font.family: c.mono; font.pixelSize: 17; font.weight: Font.Bold }
    contentTop: c.top - (c.compact ? 0 : 2) + Math.ceil(name17.height) + (c.compact ? 18 : 28)

    // Settings' gear at the title's right, only while the pointer is on the line, as Mail's (⌘, opens them too). It sits in
    // the rows' column, over Projects' + and the counts, at the +'s size, with the touch guidelines' 44 px target (#4014)
    titleRightMargin: navButtonsRight
    titleItems: [
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            visible: side.titleHovered
            hitSize: 44
            c: side.c
            glyph: "settings"; glyphColor: c.faint
            tip: "Settings"; keys: "⌘,"; tipAlign: "right"
            onClicked: side.settings()
        },
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            visible: side.alone
            hitSize: 44
            c: side.c
            glyph: "panel-left-close"
            tip: "Back to the tasks"; keys: "Esc"; tipAlign: "right"
            onClicked: side.hide()
        }
    ]

    Repeater {
        id: repeater
        model: side.sources
        delegate: ColumnLayout {
            id: entry
            required property var modelData
            required property int index
            readonly property Item box: more ? moreHeading : row
            readonly property bool more: modelData.kind === "more"
            readonly property bool picked: index === side.current
            readonly property bool project: modelData.kind === "list" || modelData.kind === "more"
            Layout.fillWidth: true
            spacing: 0
            // The projects' heading before the first list, and a gap before Done
            AppNavSection {
                visible: entry.project && (entry.index === 0 || ["list", "more"].indexOf(side.sources[entry.index - 1].kind) < 0)
                c: side.c
                text: "Projects"
                glyph: "plus"; tip: "New project"; keys: "⇧N  ⌘⇧N"
                onClicked: side.newList()
            }
            Item { implicitHeight: entry.modelData.kind === "done" ? (side.c.compact ? 12 : 18) : 0 }
            // More, a heading as Projects is, that folds the projects not pinned under it (#4135): a row it was, which
            // read as one more project
            AppNavSection {
                id: moreHeading
                visible: entry.more
                c: side.c
                text: entry.modelData.name
                folds: true
                open: !!entry.modelData.open
                onToggled: side.picked(entry.index)
            }
            AppNavRow {
                id: row
                visible: !entry.more
                c: side.c
                glyph: entry.modelData.glyph
                label: entry.modelData.name
                count: entry.modelData.count === 0 ? "" : entry.modelData.count
                countColor: entry.modelData.kind === "needs" ? side.c.primary : side.c.faint
                opacity: entry.index === side.pinFrom ? 0.45 : 1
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
                // A project dragged to another place; an archived one (⌘K went to it) has none
                DragHandler {
                    target: null
                    enabled: entry.modelData.kind === "list" && !entry.modelData.archived
                    xAxis.enabled: false
                    acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                    cursorShape: Qt.ClosedHandCursor
                    onActiveChanged: {
                        if (active) { side.pinRows = side.sources; side.pinFrom = entry.index; side.pinOver(centroid.scenePosition) }
                        else side.pinDrop()
                    }
                    onCentroidChanged: if (active) side.pinOver(centroid.scenePosition)
                }
                Rectangle {
                    parent: entry.box       // More's heading too
                    visible: side.pinFrom >= 0 && side.pinTo === entry.index
                    x: 6; width: parent.width - 12; height: 2; radius: 1
                    y: side.pinAfter ? parent.height : -2
                    color: side.c.accent
                }
            }
        }
    }
    Item { Layout.fillHeight: true }
}
