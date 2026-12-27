import QtQuick
import qs
import QtQuick.Layouts
import Quickshell
import qs.kit

// Files' sidebar: Places' three parts as PlaceRows (✕, eject and dragging are theirs, the drops SidebarDrop's): Files' own
// group, a gap, the bookmarks, the disks and the trash. While a folder is dragged, a group with nothing in it shows a slot
// to drop it in, so a folder can always go to the other group, and one from the list has a slot under the bookmarks
// always. The keys reach it with Tab (↑ ↓ j k move, ⏎ l → go there), and the row the window is in shows picked.
AppSidebar {
    id: root
    required property var app             // the window: places, path, trashShown, sideIndex, pane, placeDrag…
    title: "Files"
    spacing: 2

    // At the title's right, while the pointer is on its line: Settings' gear, as Mail's (⌘, opens them too)
    titleItems: [
        AppIconButton {
            anchors.verticalCenter: parent.verticalCenter
            visible: root.titleHovered
            implicitWidth: 22
            c: root.c
            glyph: "settings"; glyphColor: root.c.faint
            tip: "Settings"; keys: "⌘,"; tipAlign: "right"
            onClicked: root.app.showSettings = true
        }
    ]

    readonly property var places: app.places
    readonly property int bookmarksAt: places.pinnedRows.length
    readonly property int othersAt: bookmarksAt + places.bookmarkRows.length

    component Slot: Rectangle {
        id: slot
        property string group
        property bool gap: false
        Layout.fillWidth: true
        Layout.leftMargin: 12; Layout.rightMargin: 12
        Layout.topMargin: gap ? 14 : 0
        implicitHeight: dropper.slotHeight; radius: 8
        readonly property bool lit: dropper.target !== null && dropper.target.slot === true && dropper.target.group === group
        color: lit ? root.c.hover : "transparent"
        border.color: lit ? root.c.accent : Qt.alpha(root.c.faint, 0.5)
        Text {
            anchors.centerIn: parent
            width: parent.width - 16; horizontalAlignment: Text.AlignHCenter
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: 9       // a narrow window's sidebar
            text: slot.group === "places" ? "Drop here to keep it at the top" : "Drop here to bookmark it"
            color: slot.lit ? root.c.text : root.c.faint; font.family: root.c.font; font.pixelSize: Theme.size.small
        }
    }

    Repeater {
        id: pinnedItems
        model: root.places.pinnedRows
        delegate: PlaceRow { required property int index; globalIndex: index; c: root.c; app: root.app; drop: dropper }
    }
    Slot { id: placesSlot; group: "places"; visible: dropper.placesSlot }
    Repeater {
        id: bookmarkItems
        model: root.places.bookmarkRows
        delegate: PlaceRow { required property int index; globalIndex: root.bookmarksAt + index; c: root.c; app: root.app; drop: dropper }
    }
    Slot { id: bookmarksSlot; group: "bookmarks"; gap: root.places.bookmarkRows.length === 0; visible: dropper.bookmarksSlot }
    Repeater {
        id: otherItems
        model: root.places.otherRows
        delegate: PlaceRow { required property int index; globalIndex: root.othersAt + index; c: root.c; app: root.app; drop: dropper }
    }
    // The free space under the places: a plain click there lets go of the marks, as one beside the list's rows does
    // (AppBlankTap, #4957); a place's row, the title's gear and a drag are their own and keep them
    Item {
        Layout.fillHeight: true
        Layout.fillWidth: true
        TapHandler {
            acceptedButtons: Qt.LeftButton
            acceptedModifiers: Qt.NoModifier
            onTapped: root.app.marks = ({})
        }
    }

    // The copies under way, at the foot: the places over them scroll when both don't fit
    foot: ColumnLayout {
        id: copies
        Layout.fillWidth: true
        spacing: 2
        Repeater {
            model: ScriptModel { values: root.visible ? root.app.ops.shown : [] }
            delegate: OpRow { c: root.c; app: root.app }
        }
    }

    // Over the rows, the gaps between them and the free space under them, but not the title nor the copies at the foot:
    // a place scrolled out of sight lies under those, and a file let go on a copy would go there, into Trash even
    SidebarDrop {
        id: dropper
        parent: root                      // not the column's, which would lay it out as a row
        y: root.contentTop - 8; width: root.width; height: root.height - y - (copies.implicitHeight > 0 ? copies.implicitHeight + root.bottomMargin : 0)
        c: root.c; app: root.app
        scrolls: root.overflows
        scrolledTo: root.scrolledTo
        rows: () => {
            const out = []
            const add = (item, row) => {
                if (!item || !item.visible) return
                const top = item.mapToItem(dropper, 0, 0).y
                out.push(Object.assign({ top: top, bottom: top + item.height }, row))
            }
            const all = (items, rows) => rows.forEach((r, i) => add(items.itemAt(i), { kind: r.kind, path: r.path }))
            all(pinnedItems, root.places.pinnedRows)
            add(placesSlot, { kind: "slot", group: "places", path: "" })
            all(bookmarkItems, root.places.bookmarkRows)
            add(bookmarksSlot, { kind: "slot", group: "bookmarks", path: "" })
            all(otherItems, root.places.otherRows)
            return out
        }
    }
}
